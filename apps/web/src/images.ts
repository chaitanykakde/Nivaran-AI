import assets from "./image-assets.json";
export function imageProps(
  src: string,
  sizes = "(max-width: 600px) 100vw, (max-width: 1000px) 50vw, 600px",
) {
  const item = assets[src as keyof typeof assets];
  return item ? { src: item.src, srcSet: item.srcSet, sizes } : { src };
}
