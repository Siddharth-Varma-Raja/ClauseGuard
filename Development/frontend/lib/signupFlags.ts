// Creating an account signs the user in straight away. Sign-up signs them out again and
// sends them to log in, so the signed-in redirect must hold off while that happens.
export const SIGNING_UP_KEY = "cg-signing-up";
// Holds the new account's email, so the login page can say so and fill it in.
export const ACCOUNT_CREATED_KEY = "cg-account-created";
