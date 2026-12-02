import type { Metadata } from "next";
import { PageHead } from "@/components/sections";
import { UsersForm } from "./users-form";

export const metadata: Metadata = { title: "Users and staff", robots: { index: false } };

export default function Page() {
  return (
    <>
      <PageHead title="Users and staff" sub="Invite staff and choose each person's role. Only a super admin can make someone an admin or a super admin, and only a super admin sets each person's permissions." />
      <UsersForm />
    </>
  );
}
