/** Uploads above this are scaled down first: phone photos are 3 to 12 MB, and hosts limit the
 * size of a request (Vercel: 4.5 MB). */
const SHRINK_ABOVE = 1_000_000;
const MAX_SIDE = 1600; // the API's IMAGE_MAX_SIDE: it would scale the picture to this anyway

function encode(canvas: HTMLCanvasElement, type: string): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, type, 0.9));
}

/** The image ready to upload, or null if the browser cannot read a file that is too big to send
 * as it is. Small files go unchanged: the API checks and re-encodes every image itself. */
export async function shrinkImage(file: File): Promise<Blob | null> {
  if (file.size <= SHRINK_ABOVE) return file;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    // WebP keeps transparency. Safari cannot write it and returns a PNG, which is large for
    // photos: those become JPEG.
    const webp = await encode(canvas, "image/webp");
    if (webp?.type === "image/webp" || (webp && webp.size <= SHRINK_ABOVE)) return webp;
    return (await encode(canvas, "image/jpeg")) ?? webp;
  } catch {
    return null;
  }
}
