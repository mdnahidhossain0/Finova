(() => {
    "use strict";

    // ------------------------------------------------------------------
    // Spline robot on the public landing page.
    //
    // The scene (prod.spline.design/9Ydt1lKk8TOLDSHR) ships with a Start
    // event that dollies "Camera 2" in over ~4s, so moving the camera
    // itself gets overwritten. Instead we:
    //   * size the robot with the render camera's lens zoom (the intro
    //     tween only animates position/rotation), and
    //   * lift the "Bot" group so its centre sits on the camera axis,
    //     offset by half the clipped bleed strip so the robot ends up
    //     centred in the *visible* frame.
    // The scene's LookAt events (head + torso follow the cursor) need
    // pointer input, which the viewer gets via events-target="global".
    // ------------------------------------------------------------------

    const stage = document.querySelector(".robot-stage");
    const viewer = stage?.querySelector("spline-viewer");
    const frame = stage?.querySelector(".robot-frame");

    if (!stage || !viewer || !frame) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");

    // Final pose of the render camera once the scene's intro settles,
    // and the robot's vertical extent relative to the Bot origin (scene units).
    const CAMERA_Y = 239.5;
    const CAMERA_DISTANCE = 497.4;
    const HALF_FOV_TAN = Math.tan((45 / 2) * Math.PI / 180);
    const ROBOT_BOTTOM = -272;      // soles of the feet
    const ROBOT_TOP = 290;          // top of the head, with room to tilt
    const ROBOT_WIDTH = 330;        // arms included, with room to swing

    const CAMERA_X = -1.3;
    const WIDTH_FILL = 0.98;        // never wider than the frame

    // Layout knobs come from CSS so each breakpoint can tune them:
    //   --robot-crop     share of the robot (from the feet up) left below the frame
    //   --robot-top-gap  space above the head, as a share of the frame height
    //   --robot-shift-x  horizontal offset, as a share of the frame width (negative = left)
    function readKnob(name, fallback) {
        const value = parseFloat(
            getComputedStyle(stage).getPropertyValue(name)
        );
        return Number.isFinite(value) ? value : fallback;
    }
    const INTRO_SETTLE_MS = 4200;   // scene's own camera intro (1s + 3s)
    const REVEAL_FALLBACK_MS = 9000;

    let spline = null;
    let bot = null;
    let botBaseY = null;
    let revealed = false;
    let resizeTimer = null;
    let fallbackTimer = null;
    let pointerFrame = null;
    let destroyed = false;

    // -----------------------------------------------------------------
    // FRAMING
    // -----------------------------------------------------------------

    function frameRobot() {

        const camera = spline?._camera;

        if (!camera?.isPerspectiveCamera || !bot) return false;

        const frameHeight = frame.clientHeight;
        const frameWidth = frame.clientWidth;
        const canvasHeight = viewer.clientHeight;

        if (!frameHeight || !frameWidth || !canvasHeight) return false;

        const crop = Math.min(Math.max(readKnob("--robot-crop", 0), 0), 0.6);
        const topGap = Math.min(Math.max(readKnob("--robot-top-gap", 0.05), 0), 0.3);
        const shiftX = Math.min(Math.max(readKnob("--robot-shift-x", 0), -0.5), 0.5);

        const unitsPerNdc = CAMERA_DISTANCE * HALF_FOV_TAN;
        const robotHeight = ROBOT_TOP - ROBOT_BOTTOM;

        // Scale so the uncropped part of the robot (head down to the crop
        // line) fills the frame below the top gap. The rest runs past the
        // frame's bottom edge and is clipped.
        const pxPerUnitForHeight =
            (frameHeight * (1 - topGap)) / ((1 - crop) * robotHeight);
        const pxPerUnitForWidth =
            (WIDTH_FILL * frameWidth) / ROBOT_WIDTH;
        const pxPerUnit = Math.min(pxPerUnitForHeight, pxPerUnitForWidth);

        // pixels per scene unit = zoom * canvasHeight / (2 * unitsPerNdc)
        const zoom = (pxPerUnit * 2 * unitsPerNdc) / canvasHeight;

        if (!Number.isFinite(zoom) || zoom <= 0) return false;

        camera.zoom = zoom;
        camera.updateProjectionMatrix();

        // Head top sits topGap below the frame top (= canvas top).
        const headFromCentrePx = canvasHeight / 2 - topGap * frameHeight;
        const headY = CAMERA_Y + headFromCentrePx / pxPerUnit;

        bot.position.y = headY - ROBOT_TOP;

        // Horizontal offset, clamped so the arms stay inside the frame.
        const robotWidthPx = ROBOT_WIDTH * pxPerUnit;
        const maxShiftPx = Math.max((frameWidth - robotWidthPx) / 2, 0);
        const shiftPx = Math.max(
            Math.min(shiftX * frameWidth, maxShiftPx),
            -maxShiftPx
        );

        bot.position.x = CAMERA_X + shiftPx / pxPerUnit;

        spline.requestRender?.();

        return true;
    }

    function scheduleFrame() {

        if (resizeTimer !== null) clearTimeout(resizeTimer);

        frameRobot();

        // The runtime debounces its own resize; frame again afterwards
        // in case it rebuilt the projection.
        resizeTimer = window.setTimeout(() => {
            resizeTimer = null;
            frameRobot();
        }, 180);
    }

    // -----------------------------------------------------------------
    // REVEAL
    // -----------------------------------------------------------------

    function reveal() {

        if (revealed || destroyed) return;

        revealed = true;

        if (fallbackTimer !== null) clearTimeout(fallbackTimer);

        stage.classList.add("is-ready");
    }

    // -----------------------------------------------------------------
    // SCENE READY
    // -----------------------------------------------------------------

    function handleLoad() {

        spline = viewer._spline || null;

        bot = spline?.findObjectByName?.("Bot") || null;

        if (bot && botBaseY === null) botBaseY = bot.position.y;

        if (!frameRobot()) {
            // Unknown scene layout: keep Spline's own framing.
            if (bot && botBaseY !== null) bot.position.y = botBaseY;
        }

        if (reducedMotion.matches) {
            // Let the scene's camera dolly finish out of sight, then fade in.
            window.setTimeout(reveal, INTRO_SETTLE_MS);
        } else {
            // Two frames so the first framed render is on screen first.
            requestAnimationFrame(() => requestAnimationFrame(reveal));
        }
    }

    // -----------------------------------------------------------------
    // POINTER PARALLAX (cards drift against the cursor)
    // -----------------------------------------------------------------

    function handlePointer(event) {

        if (reducedMotion.matches || !finePointer.matches) return;

        const x = event.clientX / window.innerWidth - 0.5;
        const y = event.clientY / window.innerHeight - 0.5;

        if (pointerFrame !== null) return;

        pointerFrame = requestAnimationFrame(() => {
            pointerFrame = null;
            stage.parentElement.style.setProperty("--px", x.toFixed(3));
            stage.parentElement.style.setProperty("--py", y.toFixed(3));
        });
    }

    // -----------------------------------------------------------------
    // CLEANUP
    // -----------------------------------------------------------------

    const resizeObserver =
        "ResizeObserver" in window ? new ResizeObserver(scheduleFrame) : null;

    function cleanup() {

        destroyed = true;

        if (resizeTimer !== null) clearTimeout(resizeTimer);
        if (fallbackTimer !== null) clearTimeout(fallbackTimer);
        if (pointerFrame !== null) cancelAnimationFrame(pointerFrame);

        resizeObserver?.disconnect();

        viewer.removeEventListener("load-complete", handleLoad);
        window.removeEventListener("resize", scheduleFrame);
        window.removeEventListener("pointermove", handlePointer);
    }

    // -----------------------------------------------------------------
    // WIRE UP
    // -----------------------------------------------------------------

    viewer.addEventListener("load-complete", handleLoad);

    if (resizeObserver) {
        resizeObserver.observe(frame);
    } else {
        window.addEventListener("resize", scheduleFrame, { passive: true });
    }

    window.addEventListener("pointermove", handlePointer, { passive: true });
    window.addEventListener("pagehide", cleanup, { once: true });

    // If the scene never loads (offline, blocked CDN), still show the stage.
    fallbackTimer = window.setTimeout(reveal, REVEAL_FALLBACK_MS);

    // The scene may have finished loading before this deferred script ran.
    window.customElements?.whenDefined?.("spline-viewer").then(() => {
        if (!spline && viewer._spline?.findObjectByName?.("Bot")) {
            handleLoad();
        }
    }).catch(() => {});

})();
