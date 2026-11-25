import type { Metadata } from "next";
import { MemberPortal } from "./portal";

export const metadata: Metadata = { title: "Member portal" };

export default function Member() {
  return <MemberPortal />;
}
