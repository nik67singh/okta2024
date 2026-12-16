import { RequireStudioRole } from "@/components/common/access";

export default function DigitalCoworkersLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return <RequireStudioRole page="coworkers">{children}</RequireStudioRole>;
}
