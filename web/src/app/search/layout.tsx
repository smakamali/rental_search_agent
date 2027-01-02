import { AccessGate } from "@/account/access-gate";

export default function SearchesLayout({ children }: LayoutProps<"/search">) {
  return <AccessGate>{children}</AccessGate>;
}
