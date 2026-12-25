import { CameraView, useCameraPermissions } from 'expo-camera';
import { useRef, useState } from 'react';
import { Linking, Modal, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button, Title, Txt } from './ui';
import { space } from '../theme/tokens';

export type CapturedFile = { uri: string; name: string; type: string };

/** Camera permission gate shared by the photo and video capture screens. */
export function useCameraGate() {
  const [permission, requestPermission] = useCameraPermissions();
  const denied = permission ? !permission.granted && !permission.canAskAgain : false;
  const ensure = async () => {
    if (permission?.granted) return true;
    const result = await requestPermission();
    return result.granted;
  };
  return { granted: permission?.granted ?? false, denied, ensure };
}

export function PermissionDenied({ onClose }: { onClose: () => void }) {
  return (
    <View style={styles.message}>
      <Title>Camera access is off</Title>
      <Txt>Finova needs the camera to photograph your ID document and record a short face video. Turn on camera access for Finova in Settings.</Txt>
      <Button label="Open Settings" onPress={() => Linking.openSettings()} />
      <Button variant="secondary" label="Close" onPress={onClose} />
    </View>
  );
}

type PhotoProps = {
  visible: boolean;
  facing: 'front' | 'back';
  title: string;
  hint: string;
  fileName: string;
  onCaptured: (file: CapturedFile) => void;
  onClose: () => void;
};

/** Full-screen camera that takes one JPEG photo (document side or face). */
export function PhotoCapture({ visible, facing, title, hint, fileName, onCaptured, onClose }: PhotoProps) {
  const camera = useRef<CameraView>(null);
  const gate = useCameraGate();
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const take = async () => {
    if (!camera.current) return;
    setBusy(true);
    setError(null);
    try {
      const photo = await camera.current.takePictureAsync({ quality: 0.7, skipProcessing: false });
      onCaptured({ uri: photo.uri, name: fileName, type: 'image/jpeg' });
    } catch {
      setError('The photo could not be taken. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} onShow={() => {
        gate.ensure().catch(() => undefined);
      }}>
      <SafeAreaView style={styles.screen}>
        {gate.denied ? (
          <PermissionDenied onClose={onClose} />
        ) : (
          <>
            <View style={styles.header}>
              <Title style={styles.title}>{title}</Title>
              <Txt style={styles.hint}>{hint}</Txt>
            </View>
            {gate.granted ? (
              <CameraView ref={camera} style={styles.camera} facing={facing} mode="picture" onCameraReady={() => setReady(true)} />
            ) : (
              <View style={styles.camera} />
            )}
            <View style={styles.footer}>
              {error ? <Txt tone="danger">{error}</Txt> : null}
              <Button label="Take photo" onPress={take} loading={busy} disabled={!ready} />
              <Button variant="secondary" label="Cancel" onPress={onClose} disabled={busy} />
            </View>
          </>
        )}
      </SafeAreaView>
    </Modal>
  );
}

export const cameraStyles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#000' },
  header: { padding: space.lg, gap: space.xs },
  title: { color: '#fff', fontSize: 22 },
  hint: { color: '#e8edf2' },
  camera: { flex: 1, backgroundColor: '#111' },
  footer: { padding: space.lg, gap: space.sm, backgroundColor: '#000' },
  message: { flex: 1, padding: space.xl, gap: space.md, justifyContent: 'center', backgroundColor: '#fff' },
});
const styles = cameraStyles;
