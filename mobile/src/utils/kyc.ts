import { File as DeviceFile } from 'expo-file-system';

import type { CapturedFile } from '../components/CameraCapture';

export type KycFileKey = 'document_front' | 'document_back' | 'face_still' | 'face_video';

/**
 * Expo's fetch (installed globally in SDK 58) serializes FormData parts that are strings or
 * Blob-like objects with `bytes()`; React Native's `{uri, name, type}` parts are not supported.
 * expo-file-system's File implements Blob, so captured files are appended as File objects.
 */
export const devicePart = (file: CapturedFile): Blob => new DeviceFile(file.uri) as unknown as Blob;

/** Build the multipart body for POST /api/v1/kyc/. */
export function buildKycForm(
  details: Record<string, string>,
  consent: boolean,
  files: Partial<Record<KycFileKey, CapturedFile>>,
  toPart: (file: CapturedFile) => Blob = devicePart,
) {
  const form = new FormData();
  Object.entries(details).forEach(([key, value]) => form.append(key, value));
  form.append('consent', consent ? 'true' : 'false');
  Object.entries(files).forEach(([key, file]) => {
    if (file) form.append(key, toPart(file));
  });
  return form;
}
