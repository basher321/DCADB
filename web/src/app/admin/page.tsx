import type { Metadata } from "next";
import { AdminDashboard } from "./dashboard";

export const metadata: Metadata = { title: "Admin portal", robots: { index: false } };

export default function Admin() {
  return (
    <>
      <div className="ph">
        <h1>Admin portal</h1>
        <p>Review applications, manage the organisation and see what changed.</p>
      </div>
      <AdminDashboard />
    </>
  );
}
