import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { DirectorySearch } from "./search";

export const metadata: Metadata = { title: "Member directory" };

export default function Directory() {
  return (
    <>
      <PageHead title="Member directory" sub="Search verified members by name, city or profession." />
      <DirectorySearch />
    </>
  );
}
