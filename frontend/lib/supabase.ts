import { createBrowserClient } from "@supabase/ssr";

const BUILD_PLACEHOLDER_URL = "https://example.supabase.co";
const BUILD_PLACEHOLDER_ANON_KEY = "build-placeholder-anon-key";

export function createClient() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!url || !anonKey) {
    if (typeof window === "undefined") {
      return createBrowserClient(BUILD_PLACEHOLDER_URL, BUILD_PLACEHOLDER_ANON_KEY);
    }
    throw new Error(
      "Missing Supabase frontend env vars. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local."
    );
  }

  return createBrowserClient(
    url,
    anonKey
  );
}
