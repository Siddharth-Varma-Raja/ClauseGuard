import { sendSignInLinkToEmail } from "firebase/auth";
import { auth } from "@/lib/firebase";

// Firebase won't let this project change where its reset and verification emails point,
// so those links open Firebase's own pages. Sign-in links are passed straight on to the
// continue URL, so both flows send one of those to /reset-password instead. Opening a
// sign-in link also marks the account's email as confirmed.
export const RESET_EMAIL_KEY = "cg_reset_email";

function linkTo(email: string, extra = "") {
  return `${window.location.origin}/reset-password?email=${encodeURIComponent(email)}${extra}`;
}

export async function sendResetLink(email: string) {
  await sendSignInLinkToEmail(auth, email, { url: linkTo(email), handleCodeInApp: true });
  window.localStorage.setItem(RESET_EMAIL_KEY, email);
}

export async function sendConfirmLink(email: string) {
  await sendSignInLinkToEmail(auth, email, { url: linkTo(email, "&confirm=1"), handleCodeInApp: true });
}
