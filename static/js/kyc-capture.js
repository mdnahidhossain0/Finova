/*
 * Identity verification capture.
 * - Shows previews of the selected document photos.
 * - Shows the back-side field only for documents that have one (NID, driving licence).
 * - Records a 9 second guided face video (front, left, right) with no audio, takes a still
 *   frame while the user faces the camera, and attaches both to the form's file inputs.
 * Without camera or MediaRecorder support, the plain file inputs stay visible as a fallback.
 */
(() => {
  "use strict";

  const form = document.querySelector("[data-kyc-form]");
  if (!form) return;

  // Document photo previews.
  form.querySelectorAll("[data-photo]").forEach((wrapper) => {
    const input = wrapper.querySelector('input[type="file"]');
    const preview = wrapper.querySelector("[data-photo-preview]");
    if (!input || !preview) return;
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (preview.src) URL.revokeObjectURL(preview.src);
      if (file && /^image\//.test(file.type)) {
        preview.src = URL.createObjectURL(file);
        preview.hidden = false;
      } else {
        preview.removeAttribute("src");
        preview.hidden = true;
      }
    });
  });

  // The back side is needed only for two-sided documents.
  const typeSelect = form.querySelector("#id_document_type");
  const back = form.querySelector("[data-document-back]");
  const syncBack = () => {
    if (!typeSelect || !back) return;
    back.hidden = !["NATIONAL_ID", "DRIVING_LICENCE"].includes(typeSelect.value);
  };
  if (typeSelect) typeSelect.addEventListener("change", syncBack);
  syncBack();

  const recorderRoot = form.querySelector("[data-face-recorder]");
  const fallback = form.querySelector("[data-face-fallback]");
  const stillInput = form.querySelector("#id_face_still");
  const videoInput = form.querySelector("#id_face_video");
  const canRecord =
    recorderRoot && stillInput && videoInput &&
    navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === "function" &&
    typeof window.MediaRecorder === "function" && typeof window.DataTransfer === "function";

  if (!canRecord) {
    const note = form.querySelector("[data-fallback-note]");
    if (note) note.hidden = false;
    return;
  }

  // Recorder available: hide the manual inputs (they still carry the recorded files).
  recorderRoot.hidden = false;
  fallback.querySelectorAll(".field").forEach((field) => { field.hidden = true; });

  const live = recorderRoot.querySelector("[data-live]");
  const result = recorderRoot.querySelector("[data-result]");
  const prompt = recorderRoot.querySelector("[data-prompt]");
  const status = recorderRoot.querySelector("[data-recorder-status]");
  const recordButton = recorderRoot.querySelector("[data-record]");
  const retakeButton = recorderRoot.querySelector("[data-retake]");

  const DURATION_MS = 9000;
  const STILL_AT_MS = 1500;
  const STEPS = [
    { at: 0, text: "Look straight at the camera" },
    { at: 3000, text: "Slowly turn your head to the left" },
    { at: 6000, text: "Now turn your head to the right" },
  ];

  let stream = null;
  let timers = [];

  const pickType = () => {
    const options = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm", "video/mp4"];
    return options.find((type) => MediaRecorder.isTypeSupported(type)) || "";
  };

  const setFile = (input, blob, name) => {
    const transfer = new DataTransfer();
    transfer.items.add(new File([blob], name, { type: blob.type }));
    input.files = transfer.files;
  };

  const stopCamera = () => {
    timers.forEach(clearTimeout);
    timers = [];
    if (stream) stream.getTracks().forEach((track) => track.stop());
    stream = null;
    live.srcObject = null;
  };

  const captureStill = () =>
    new Promise((resolve) => {
      const canvas = document.createElement("canvas");
      canvas.width = live.videoWidth || 640;
      canvas.height = live.videoHeight || 480;
      canvas.getContext("2d").drawImage(live, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.92);
    });

  const record = async () => {
    recordButton.disabled = true;
    retakeButton.hidden = true;
    result.hidden = true;
    if (result.src) URL.revokeObjectURL(result.src);
    live.hidden = false;
    status.textContent = "Allow camera access when your browser asks.";
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
    } catch (error) {
      status.textContent = "The camera could not start. Allow camera access, or upload a photo and video below.";
      recordButton.disabled = false;
      fallback.querySelectorAll(".field").forEach((field) => { field.hidden = false; });
      return;
    }
    live.srcObject = stream;
    await live.play().catch(() => undefined);

    const mimeType = pickType();
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType, videoBitsPerSecond: 1000000 } : undefined);
    const chunks = [];
    let still = null;
    recorder.addEventListener("dataavailable", (event) => { if (event.data && event.data.size) chunks.push(event.data); });
    recorder.addEventListener("stop", () => {
      const type = (recorder.mimeType || mimeType || "video/webm").split(";")[0];
      const video = new Blob(chunks, { type });
      stopCamera();
      prompt.textContent = "";
      if (!still || video.size < 50 * 1024) {
        status.textContent = "The recording was too short. Record again.";
        recordButton.disabled = false;
        return;
      }
      setFile(videoInput, video, type === "video/mp4" ? "face-video.mp4" : "face-video.webm");
      setFile(stillInput, still, "face-photo.jpg");
      live.hidden = true;
      result.src = URL.createObjectURL(video);
      result.hidden = false;
      recordButton.hidden = true;
      retakeButton.hidden = false;
      status.textContent = "Recorded. Play it back to check your face is clear, then submit.";
    });

    status.textContent = "Recording...";
    recorder.start(500);
    STEPS.forEach((step) => timers.push(setTimeout(() => { prompt.textContent = step.text; }, step.at)));
    timers.push(setTimeout(async () => { still = await captureStill(); }, STILL_AT_MS));
    timers.push(setTimeout(() => { if (recorder.state !== "inactive") recorder.stop(); }, DURATION_MS));
  };

  recordButton.addEventListener("click", record);
  retakeButton.addEventListener("click", () => {
    stillInput.value = "";
    videoInput.value = "";
    recordButton.hidden = false;
    record();
  });

  form.addEventListener("submit", (event) => {
    if (!videoInput.files.length || !stillInput.files.length) {
      event.preventDefault();
      status.textContent = "Record the face video before submitting.";
      recordButton.focus();
    }
  });

  window.addEventListener("pagehide", stopCamera);
})();
