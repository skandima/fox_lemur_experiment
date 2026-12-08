import { initializeApp } from "firebase/app";
import { getFirestore, collection, addDoc } from "firebase/firestore";

if (!import.meta.env.VITE_FIREBASE_API_KEY) {
  throw new Error(
    "Missing VITE_FIREBASE_API_KEY. Copy .env.example to .env.local and fill it in."
  );
}

const app = initializeApp({
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: "fox-lemur-experiment.firebaseapp.com",
  projectId: "fox-lemur-experiment",
  storageBucket: "fox-lemur-experiment.firebasestorage.app",
  messagingSenderId: "497375617155",
  appId: "1:497375617155:web:1af9f9236b209a0b24bbb6"
});

export const db = getFirestore(app);

export async function saveToFirebase(data) {
  try {
    await addDoc(collection(db, "responses"), data);
  } catch (e) {
    console.error("Firebase error:", e);
  }
}
