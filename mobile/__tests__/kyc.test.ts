jest.mock('expo-camera', () => ({ CameraView: () => null, useCameraPermissions: () => [null, jest.fn(), jest.fn()] }));
jest.mock('expo-file-system', () => ({ File: jest.fn() }));

import { FACE_PROMPTS, FACE_VIDEO_MS } from '../src/components/FaceVideoCapture';
import { buildKycForm } from '../src/utils/kyc';

type Part = [string, unknown];

class RecordingFormData {
  parts: Part[] = [];
  append(name: string, value: unknown) {
    this.parts.push([name, value]);
  }
}

describe('buildKycForm', () => {
  const original = globalThis.FormData;
  beforeAll(() => {
    (globalThis as unknown as { FormData: unknown }).FormData = RecordingFormData;
  });
  afterAll(() => {
    globalThis.FormData = original;
  });

  it('sends details, consent and every captured file as multipart parts', () => {
    const form = buildKycForm(
      { legal_name: 'Nadia Rahman', document_type: 'NATIONAL_ID' },
      true,
      {
        document_front: { uri: 'file:///front.jpg', name: 'document-front.jpg', type: 'image/jpeg' },
        face_video: { uri: 'file:///face.mp4', name: 'face-video.mp4', type: 'video/mp4' },
      },
      (file) => file as unknown as Blob,
    );
    const byName = Object.fromEntries((form as unknown as RecordingFormData).parts) as Record<string, unknown>;
    expect(byName.legal_name).toBe('Nadia Rahman');
    expect(byName.consent).toBe('true');
    expect(byName.document_front).toEqual({ uri: 'file:///front.jpg', name: 'document-front.jpg', type: 'image/jpeg' });
    expect((byName.face_video as { type: string }).type).toBe('video/mp4');
    expect(byName.document_back).toBeUndefined();
  });
});

describe('face video prompts', () => {
  it('cover front, left and right within the recording', () => {
    expect(FACE_PROMPTS.map((step) => step.text)).toEqual([
      'Look straight at the camera',
      'Slowly turn your head to the left',
      'Now turn your head to the right',
    ]);
    expect(FACE_PROMPTS.every((step) => step.at < FACE_VIDEO_MS)).toBe(true);
    expect(FACE_VIDEO_MS).toBe(9000);
  });
});

