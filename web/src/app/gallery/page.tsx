import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { getGallery } from "@/lib/live";
import { GalleryGrid } from "./grid";

export const metadata: Metadata = { title: "Gallery" };

export default async function Gallery() {
  const items = await getGallery();
  return (
    <>
      <PageHead title="Gallery" sub="Photos, videos and media from our community." />
      <GalleryGrid items={items} />
    </>
  );
}
