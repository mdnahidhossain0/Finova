import { CameraView } from 'expo-camera';
import { useEffect, useRef, useState } from 'react';
import { Modal, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { cameraStyles, PermissionDenied, useCameraGate, type CapturedFile } from './CameraCapture';
import { Button, Title, Txt } from './ui';

export const FACE_PROMPTS = [
  { at: 0, text: 'Look straight at the camera' },
  { at: 3000, text: 'Slowly turn your head to the left' },
  { at: 6000, text: 'Now turn your head to the right' },
] as const;
export const FACE_VIDEO_MS = 9000;

type Props = {
  visible: boolean;
  onCaptured: (video: CapturedFile) => void;
  onClose: () => void;
};

/** Records the silent 9 second guided face video (front, left, right) with the front camera. */
export function FaceVideoCapture({ visible, onCaptured, onClose }: Props) {
  const camera = useRef<CameraView>(null);
  const gate = useCameraGate();
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const [ready, setReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [prompt, setPrompt] = useState('');
  const [error, setError] = useState<string | null>(null);

  const clearTimers = () => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
  };
  useEffect(() => clearTimers, []);

  const record = async () => {
    if (!camera.current) return;
    setError(null);
    setRecording(true);
    FACE_PROMPTS.forEach((step) => timers.current.push(setTimeout(() => setPrompt(step.text), step.at)));
    timers.current.push(setTimeout(() => camera.current?.stopRecording(), FACE_VIDEO_MS));
    try {
      const result = await camera.current.recordAsync({ maxDuration: FACE_VIDEO_MS / 1000 + 1 });
      if (!result?.uri) throw new Error('no video');
      const mov = result.uri.toLowerCase().endsWith('.mov');
      onCaptured({ uri: result.uri, name: mov ? 'face-video.mov' : 'face-video.mp4', type: mov ? 'video/quicktime' : 'video/mp4' });
    } catch {
      setError('The video could not be recorded. Try again.');
    } finally {
      clearTimers();
      setRecording(false);
      setPrompt('');
    }
  };

  const cancel = () => {
    if (recording) camera.current?.stopRecording();
    clearTimers();
    onClose();
  };

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={cancel} onShow={() => {
        gate.ensure().catch(() => undefined);
      }}>
      <SafeAreaView style={cameraStyles.screen}>
        {gate.denied ? (
          <PermissionDenied onClose={cancel} />
        ) : (
          <>
            <View style={cameraStyles.header}>
              <Title style={cameraStyles.title}>Face video</Title>
              <Txt style={cameraStyles.hint}>Keep your face inside the oval. Recording takes 9 seconds and has no sound.</Txt>
            </View>
            <View style={cameraStyles.camera}>
              {gate.granted ? (
                <CameraView
                  ref={camera}
                  style={StyleSheet.absoluteFill}
                  facing="front"
                  mode="video"
                  mute
                  videoQuality="480p"
                  onCameraReady={() => setReady(true)}
                />
              ) : null}
              <View pointerEvents="none" style={styles.oval} />
              {prompt ? (
                <View style={styles.promptBar} accessibilityLiveRegion="assertive">
                  <Txt style={styles.prompt}>{prompt}</Txt>
                </View>
              ) : null}
            </View>
            <View style={cameraStyles.footer}>
              {error ? <Txt tone="danger">{error}</Txt> : null}
              <Button label={recording ? 'Recording...' : 'Start recording'} onPress={record} loading={recording} disabled={!ready || recording} />
              <Button variant="secondary" label="Cancel" onPress={cancel} />
            </View>
          </>
        )}
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  oval: { position: 'absolute', top: '14%', bottom: '22%', left: '18%', right: '18%', borderRadius: 999, borderWidth: 3, borderStyle: 'dashed', borderColor: 'rgba(255,255,255,0.8)' },
  promptBar: { position: 'absolute', left: 0, right: 0, bottom: 0, padding: 14, backgroundColor: 'rgba(0,0,0,0.6)' },
  prompt: { color: '#fff', fontWeight: '700', textAlign: 'center', fontSize: 17 },
});
