import { Suspense } from "react";
import { StartPage } from "@/account/start-page";

/** With sample homes there is nobody to sign in, so this address goes to the searches. */
export default function Page() {
  return (
    <Suspense>
      <StartPage />
    </Suspense>
  );
}
