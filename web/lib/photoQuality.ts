// Checks a photo BEFORE it is uploaded: too dark, too bright, empty or blurry.
// It runs in the browser on a small copy of the photo, so it is instant and
// nothing is sent anywhere. The limits were chosen by measuring the sample
// photos and blurred or darkened copies of them (see docs/photo-quality.md).

export type QualityIssue = "too_dark" | "too_bright" | "empty" | "blurry" | "unreadable";

export const THRESHOLDS = {
  tooDark: 40, // average brightness (0 to 255) below this
  tooBright: 225, // average brightness above this
  emptyContrast: 8, // brightness variation below this means a flat picture
  blurry: 80, // sharpness score (Laplacian variance) below this
};

const CHECK_SIZE = 256; // the longest side of the small copy that is measured

export const QUALITY_MESSAGES: Record<QualityIssue, string> = {
  too_dark: "This photo is too dark to see the problem.",
  too_bright: "This photo is too bright to see the problem.",
  empty: "This photo looks empty or covered.",
  blurry: "This photo looks blurry.",
  unreadable: "This photo could not be opened. Please choose another one.",
};

// Works on raw pixels (RGBA, 4 numbers per pixel). Returns the first problem found, or null.
export function analyzePixels(
  data: ArrayLike<number>,
  width: number,
  height: number
): QualityIssue | null {
  const count = width * height;
  if (count === 0 || data.length < count * 4) return "unreadable";

  const luma = new Float64Array(count);
  let sum = 0;
  for (let i = 0; i < count; i++) {
    const y = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
    luma[i] = y;
    sum += y;
  }
  const mean = sum / count;

  let squares = 0;
  for (let i = 0; i < count; i++) squares += (luma[i] - mean) ** 2;
  const contrast = Math.sqrt(squares / count);

  if (mean < THRESHOLDS.tooDark) return "too_dark";
  if (mean > THRESHOLDS.tooBright) return "too_bright";
  if (contrast < THRESHOLDS.emptyContrast) return "empty";

  // Sharpness: how strongly each pixel differs from its four neighbours.
  // A blurry picture has almost no sharp edges, so these differences are tiny.
  if (width >= 3 && height >= 3) {
    let lapSum = 0;
    let lapSquares = 0;
    let n = 0;
    for (let y = 1; y < height - 1; y++) {
      for (let x = 1; x < width - 1; x++) {
        const i = y * width + x;
        const lap = 4 * luma[i] - luma[i - 1] - luma[i + 1] - luma[i - width] - luma[i + width];
        lapSum += lap;
        lapSquares += lap * lap;
        n++;
      }
    }
    const variance = lapSquares / n - (lapSum / n) ** 2;
    if (variance < THRESHOLDS.blurry) return "blurry";
  }
  return null;
}

// Opens the photo, makes a small copy, and checks it.
export async function checkPhotoQuality(file: File): Promise<QualityIssue | null> {
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, CHECK_SIZE / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) return null; // cannot check here, so do not block the citizen
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, width, height);
    bitmap.close();

    const pixels = context.getImageData(0, 0, width, height).data;
    return analyzePixels(pixels, width, height);
  } catch {
    return "unreadable";
  }
}
