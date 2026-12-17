// No look-alikes such as 0/O or 1/l, so it's easy to read out or type
const CHARACTERS = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";

/** A random 12-character password. crypto is the browser's secure random source; Math.random() can be guessed. */
export const temporaryPassword = () =>
  Array.from(crypto.getRandomValues(new Uint32Array(12)), (n) => CHARACTERS[n % CHARACTERS.length]).join("");
