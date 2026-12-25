import type { Metadata } from "next";

import LegalPage from "@/components/LegalPage";

export const metadata: Metadata = { title: "Terms of service · ClearPath" };

const CONTACT = "danielmisganaw192021@gmail.com";

export default function TermsPage() {
  return (
    <LegalPage title="Terms of service" updated="25 December 2026">
      <p>By creating an account or using ClearPath, you agree to these terms.</p>

      <h2>What ClearPath is</h2>
      <p>
        ClearPath gives <strong>estimates</strong> of customs duties and taxes, suggests HS codes, lists the permits and
        documents usually needed, and follows shipments. It uses the official tariff and exchange rates from the
        Ethiopian Electronic Single Window and, for other countries, World Bank WITS data.
      </p>

      <h2>Estimates, not assessments</h2>
      <ul>
        <li>
          The Ethiopian Customs Commission (or the customs of the importing country) makes the final classification and
          assessment. Customs may revalue goods or apply other charges.
        </li>
        <li>HS codes suggested by ClearPath, including AI suggestions, must be confirmed by a licensed customs agent.</li>
        <li>Permit and document lists are a guide; agency rules change. Confirm with the agency or your agent.</li>
        <li>
          You decide what to buy, ship and declare. ClearPath is not liable for duties, fines, delays or losses that
          follow from using an estimate.
        </li>
      </ul>

      <h2>Your account</h2>
      <ul>
        <li>Keep your password to yourself; you are responsible for what is done with your account.</li>
        <li>Only upload documents you are allowed to share. Don&apos;t use ClearPath for anything unlawful.</li>
        <li>We may suspend accounts that misuse the service, for example by trying to get around payments.</li>
      </ul>

      <h2>Trial, credits and plans</h2>
      <ul>
        <li>New accounts get a free trial. After it, you buy shipment credits or a monthly or yearly plan.</li>
        <li>One credit opens one shipment. Credits don&apos;t expire. Plans run for the period paid and don&apos;t renew by themselves.</li>
        <li>
          Telebirr payments count once ClearPath has confirmed them, automatically or by hand. Each transaction number
          can be used once.
        </li>
        <li>
          If you paid and didn&apos;t receive what you bought, or paid twice by mistake, email us with the transaction
          number and we&apos;ll put it right or refund it.
        </li>
      </ul>

      <h2>Availability</h2>
      <p>
        ClearPath is in beta. We try to keep it running and accurate, but it may be unavailable at times, and features
        and prices may change. We&apos;ll tell you in the app before a price change applies to you.
      </p>

      <h2>Contact</h2>
      <p>
        Questions about these terms: 
        <a className="font-medium text-emerald-700 hover:underline" href={`mailto:${CONTACT}`}>
          {CONTACT}
        </a>
        .
      </p>
    </LegalPage>
  );
}
