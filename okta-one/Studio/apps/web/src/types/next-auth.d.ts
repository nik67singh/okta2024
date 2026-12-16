import type { ProfileAttributes } from "@/lib/okta-profile-attributes";
import type { DefaultSession } from "next-auth";

declare module "next-auth" {
  interface Session {
    accessToken: string;
    idToken: string;
    groups: string[];
    profileAttributes?: ProfileAttributes;
    error?: string;
    user: DefaultSession["user"] & {
      id: string;
      companyName?: string;
    };
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    accessToken?: string;
    idToken?: string;
    accessTokenExpires?: number;
    refreshToken?: string;
    groups?: string[];
    profileAttributes?: ProfileAttributes;
    email?: string;
    error?: string;
  }
}
