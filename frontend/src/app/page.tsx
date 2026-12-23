import { redirect } from "next/navigation";

// The applications page sends unauthenticated visitors to /login.
export default function Home() {
  redirect("/applications");
}
