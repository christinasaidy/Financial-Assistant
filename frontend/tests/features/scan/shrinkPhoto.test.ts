/**
 * shrinkPhoto with a fake expo-image-manipulator: what it resizes, what it converts to JPEG, and what it sends as is.
 */
import { SHORT_SIDE_PX, shrinkPhoto } from '@/features/scan/data/apiScanUploader';

type Size = { width: number; height: number };

const mockEdits: { resized: Size[]; saved: { format: string; compress: number; size: Size }[] } = { resized: [], saved: [] };
let mockOriginalSize: Size = { width: 0, height: 0 };

jest.mock('expo-image-manipulator', () => ({
  SaveFormat: { JPEG: 'jpeg', PNG: 'png' },
  ImageManipulator: {
    manipulate: () => {
      let size = mockOriginalSize;
      const image = () => ({
        ...size,
        saveAsync: async (options: { format: string; compress: number }) => {
          mockEdits.saved.push({ ...options, size });
          return { uri: 'file:///copy.jpg', ...size };
        },
      });
      return {
        renderAsync: async () => image(),
        reset: () => {
          size = mockOriginalSize;
        },
        resize: (to: Size) => {
          mockEdits.resized.push(to);
          size = to;
        },
      };
    },
  },
}));

beforeEach(() => {
  mockEdits.resized = [];
  mockEdits.saved = [];
});

function photoOf(width: number, height: number, mimeType: string) {
  mockOriginalSize = { width, height };
  return { uri: 'file:///photo', mimeType };
}

describe('shrinkPhoto', () => {
  it('shrinks a big camera photo to a JPEG with a short side of SHORT_SIDE_PX', async () => {
    const result = await shrinkPhoto(photoOf(4032, 3024, 'image/jpeg'));
    expect(mockEdits.resized).toEqual([{ width: 1600, height: SHORT_SIDE_PX }]);
    expect(mockEdits.saved).toEqual([{ format: 'jpeg', compress: 0.8, size: { width: 1600, height: 1200 } }]);
    expect(result).toEqual({ uri: 'file:///copy.jpg', mimeType: 'image/jpeg' });
  });

  it('sends a JPEG that is already small as it is', async () => {
    const photo = photoOf(1200, 1687, 'image/jpeg');
    expect(await shrinkPhoto(photo)).toBe(photo);
    expect(mockEdits.saved).toEqual([]);
  });

  it('converts a small screenshot or gallery PNG to JPEG without resizing it (2026-11-30)', async () => {
    const result = await shrinkPhoto(photoOf(1170, 2532, 'image/png'));
    expect(mockEdits.resized).toEqual([]);
    expect(mockEdits.saved).toEqual([{ format: 'jpeg', compress: 0.8, size: { width: 1170, height: 2532 } }]);
    expect(result).toEqual({ uri: 'file:///copy.jpg', mimeType: 'image/jpeg' });
  });

  it('shrinks and converts a big PNG', async () => {
    const result = await shrinkPhoto(photoOf(2400, 4000, 'image/png'));
    expect(mockEdits.resized).toEqual([{ width: 1200, height: 2000 }]);
    expect(result.mimeType).toBe('image/jpeg');
  });

  it('treats "image/jpg" as a JPEG too', async () => {
    const photo = photoOf(800, 1000, 'image/jpg');
    expect(await shrinkPhoto(photo)).toBe(photo);
  });
});
