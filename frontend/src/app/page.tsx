import Link from "next/link";

export default function Home() {
  return (
    <div className="max-w-reading space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Your household book</h1>
      <p className="text-fg-secondary">
        Record money in and out in plain language. Every entry balances, and nothing posted is ever edited:
        mistakes are corrected by reversal, so the history stays complete.
      </p>
      <ul className="list-disc space-y-1 pl-6">
        <li>
          <Link className="text-fg-link underline hover:text-fg-link-hover" href="/record">
            Record money in or out
          </Link>
        </li>
        <li>
          <Link className="text-fg-link underline hover:text-fg-link-hover" href="/review">
            Categorise what is left
          </Link>
        </li>
        <li>
          <Link className="text-fg-link underline hover:text-fg-link-hover" href="/trial-balance">
            Check the trial balance
          </Link>
        </li>
      </ul>
    </div>
  );
}
