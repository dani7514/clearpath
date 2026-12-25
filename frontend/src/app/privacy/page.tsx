import type { Metadata } from "next";

import LegalPage from "@/components/LegalPage";

export const metadata: Metadata = { title: "Privacy policy · ClearPath" };

const CONTACT = "danielmisganaw192021@gmail.com";

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy" updated="25 December 2026">
      <p>
        ClearPath helps importers estimate customs duties and taxes, find the permits they need, and follow their
        shipments. This page explains what we keep about you, why, and what you can ask us to do with it.
      </p>

      <h2>What we keep</h2>
      <ul>
        <li>
          <strong>Your account:</strong> your email address, your name if you give it, and your password stored only as
          a one-way hash. If you sign in with Google, we receive your name, email address and a Google account ID; we
          never see your Google password.
        </li>
        <li>
          <strong>Your shipments:</strong> the invoices you upload or the goods you type in, the HS codes and costs you
          enter, and the results we calculate, so you can come back to them.
        </li>
        <li>
          <strong>Tracking numbers</strong> you add, and the status we fetch for them.
        </li>
        <li>
          <strong>Payments:</strong> for Telebirr, the transaction number you enter and what the public Telebirr receipt
          shows (payer name, amount, date). We never receive your Telebirr PIN, card or bank details.
        </li>
        <li>
          <strong>On your device:</strong> your sign-in is kept in your browser&apos;s local storage. We use no
          advertising or tracking cookies.
        </li>
      </ul>

      <h2>Who else handles it</h2>
      <ul>
        <li>
          <strong>Google Gemini</strong> reads uploaded invoices. During the beta this uses Gemini&apos;s free tier, and
          Google may use what is sent to improve its products. For confidential documents, type the goods in instead:
          no AI is used for that.
        </li>
        <li>
          <strong>Render</strong> hosts the website, the server and the database (in Frankfurt, Germany).
        </li>
        <li>
          <strong>ShipsGo</strong> receives the container or air waybill numbers you ask us to track live.
        </li>
        <li>
          <strong>Ethio Telecom</strong>: we open the public Telebirr receipt for the transaction number you give us.
        </li>
        <li>
          <strong>Gmail</strong> sends account emails such as password reset links.
        </li>
      </ul>
      <p>We don&apos;t sell your data or share it with anyone else, unless the law requires it.</p>

      <h2>Why we use it</h2>
      <p>
        Only to run ClearPath for you: to sign you in, read your invoices, calculate estimates, track shipments, check
        payments and email you about your account. We don&apos;t send marketing email.
      </p>

      <h2>How long we keep it</h2>
      <p>
        As long as your account exists. When you ask us to delete your account, we delete it and your shipments within
        30 days, except payment records we must keep for accounting.
      </p>

      <h2>Your choices</h2>
      <p>
        You can ask for a copy of your data, a correction, or deletion of your account by emailing 
        <a className="font-medium text-emerald-700 hover:underline" href={`mailto:${CONTACT}`}>
          {CONTACT}
        </a>
        . If you signed in with Google, you can also remove ClearPath&apos;s access at
        myaccount.google.com/permissions.
      </p>

      <h2>Changes</h2>
      <p>If we change this policy, we&apos;ll update the date above and, for important changes, tell you in the app.</p>
    </LegalPage>
  );
}
