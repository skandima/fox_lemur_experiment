// Stands in for ../../firebase.js so smoke tests never touch the real
// Firestore (which would bump meta/condition_counts and write responses).
export const db = {};
export async function saveToFirebase(data) {
  (window.__smokeSaved ||= []).push(data);
}
