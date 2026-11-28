import { redirect } from "next/navigation";

// The run list arrives with multi-document runs; until then the home page is "new run".
export default function Home() {
  redirect("/runs/new");
}
