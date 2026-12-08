import { initializeApp } from "firebase/app";
import { getFirestore, collection, addDoc } from "firebase/firestore";

const app = initializeApp({
  apiKey: "AIzaSyD1fODGn_eBAe3M6Mlvygq3bNoL92GWbDQ",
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
