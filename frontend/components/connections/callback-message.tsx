import { Alert } from "@/components/ui/alert";

// Messages for the ?result= code the backend adds after Google sends the user back.
const MESSAGES: Record<string, { tone: "success" | "error" | "info"; text: string }> = {
  connected: { tone: "success", text: "Your Gmail account is connected." },
  reconnected: { tone: "success", text: "Your Gmail account is connected again." },
  already_connected: { tone: "info", text: "This Gmail account was already connected. Its access has been renewed." },
  denied: { tone: "info", text: "You cancelled on Google's page, so nothing was connected." },
  scope_missing: {
    tone: "error",
    text: "Google did not give all the permissions we need. Please try again and keep every box ticked.",
  },
  account_mismatch: {
    tone: "error",
    text: "You picked a different Google account. To reconnect, choose the same Gmail address as before.",
  },
  invalid_state: {
    tone: "error",
    text: "That sign-in link expired or was already used. Please press Connect Gmail again.",
  },
  failed: { tone: "error", text: "We could not connect your Gmail account. Please try again." },
};

export function CallbackMessage({ result }: { result: string | null }) {
  if (!result) return null;
  const msg = MESSAGES[result] ?? MESSAGES.failed;
  return <Alert tone={msg.tone}>{msg.text}</Alert>;
}
