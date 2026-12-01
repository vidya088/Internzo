import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";
import { getAuth } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";
import { getFirestore } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-firestore.js";

const firebaseConfig = {
  apiKey: "AIzaSyBqSlWR4B3wtdg1UcCoHQp8X4MyglbI58c",
  authDomain: "youth-internship-finder-704df.firebaseapp.com",
  projectId: "youth-internship-finder-704df",
  storageBucket: "youth-internship-finder-704df.firebasestorage.app",
  messagingSenderId: "271672122416",
  appId: "1:271672122416:web:662a80a8cc256c162021f5"
};

const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
const db = getFirestore(app);

export { app, auth, db, firebaseConfig };
