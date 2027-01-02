// Input checks for the citizen report form (Week 2, task 5).
// Limits match the Supabase "reports" bucket: 10 MB per file, images and audio only.

export const MAX_PHOTOS = 5;
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;
export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

export const MAX_VOICE_BYTES = 10 * 1024 * 1024;
export const MAX_VOICE_SECONDS = 120;

export const MAX_TEXT_LENGTH = 1000;

// A rough box around Pakistan. Change it here if the project moves elsewhere.
export const PAKISTAN_BOUNDS = {
  minLat: 23.5,
  maxLat: 37.2,
  minLng: 60.8,
  maxLng: 77.9,
};

export type Coords = { lat: number; lng: number };

export type FieldErrors = {
  content?: string; // nothing was provided at all
  text?: string;
  photos?: string; // a photo is still being checked, or has a problem nobody answered
  location?: string;
};

function megabytes(bytes: number): string {
  return (bytes / (1024 * 1024)).toFixed(1);
}

// Returns a message if the photo is not allowed, or null if it is fine.
export function validatePhotoFile(file: {
  type: string;
  size: number;
}): string | null {
  if (!PHOTO_TYPES.includes(file.type)) {
    return "is not allowed. Please use a JPG, PNG or WebP photo.";
  }
  if (file.size === 0) {
    return "is empty.";
  }
  if (file.size > MAX_PHOTO_BYTES) {
    return `is too large (${megabytes(file.size)} MB). The maximum is ${megabytes(MAX_PHOTO_BYTES)} MB.`;
  }
  return null;
}

// Returns a message if the voice note is not allowed, or null if it is fine.
export function validateVoiceBlob(blob: { size: number }): string | null {
  if (blob.size === 0) {
    return "The recording is empty. Please try again.";
  }
  if (blob.size > MAX_VOICE_BYTES) {
    return `The recording is too large (${megabytes(blob.size)} MB). The maximum is ${megabytes(MAX_VOICE_BYTES)} MB.`;
  }
  return null;
}

export function validateLocation(coords: Coords | null): string | null {
  if (!coords) {
    return "Please share the location of the problem.";
  }
  const { lat, lng } = coords;
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
    return "The location is not valid. Please try again.";
  }
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
    return "The location is not valid. Please try again.";
  }
  const b = PAKISTAN_BOUNDS;
  if (lat < b.minLat || lat > b.maxLat || lng < b.minLng || lng > b.maxLng) {
    return "This location is outside Pakistan. CivicPulse only accepts reports from Pakistan.";
  }
  return null;
}

export function validateReport(input: {
  text: string;
  photoCount: number;
  hasVoice: boolean;
  coords: Coords | null;
  // photos still being checked, and photos with a problem that was not answered
  photoStatus?: { checking: number; flagged: number };
}): FieldErrors {
  const errors: FieldErrors = {};
  const text = input.text.trim();

  if (!text && input.photoCount === 0 && !input.hasVoice) {
    errors.content = "Please add a description, a photo or a voice note.";
  }
  if (text.length > MAX_TEXT_LENGTH) {
    errors.text = `The description is too long (${text.length} characters). The maximum is ${MAX_TEXT_LENGTH}.`;
  }
  const status = input.photoStatus;
  if (status && status.checking > 0) {
    errors.photos = "Please wait a moment, your photos are still being checked.";
  } else if (status && status.flagged > 0) {
    errors.photos =
      "Some photos may be hard to read. Please retake them, or choose \"Use anyway\" under each one.";
  }
  const locationError = validateLocation(input.coords);
  if (locationError) {
    errors.location = locationError;
  }
  return errors;
}

export function hasErrors(errors: FieldErrors): boolean {
  return Object.values(errors).some(Boolean);
}
