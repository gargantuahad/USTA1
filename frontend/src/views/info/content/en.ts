import type { InfoContent } from "./types";

// See ru.ts about the numbers and about the legal texts being drafts.
export const content: InfoContent = {
  draft: "This is a draft for the test launch. A lawyer has not reviewed it yet.",
  contactTitle: "Contact support",
  contactText: "Write to us and include the order number if it is about an order. Never share your password: support does not ask for it.",
  contactMissing: "The support contact will appear here before the site opens.",
  help: {
    title: "Help",
    sections: [
      {
        title: "How to order",
        text: [
          "Find a service, choose a package, describe the task and pay. The platform holds the money. The seller sees that the order is paid and starts working.",
          "When the work is delivered, check it. You can accept it or ask for changes: the package says how many times.",
          "If you do nothing for 3 days after delivery, the order completes by itself.",
        ],
      },
      {
        title: "How to sell",
        text: [
          "Register as a seller, describe your service, add packages with prices and send it for review. Buyers see it once it is approved.",
          "The platform keeps 10% of each order. The rest can be paid out 14 days after the order is completed. The smallest payout is 1,000 som.",
        ],
      },
      {
        title: "When something goes wrong",
        text: [
          "First write to the other side in the order's conversation. If you cannot agree, open a dispute on the order page: an administrator reads the conversation and decides who gets the money.",
          "If someone cheats, insults you or asks you to pay outside the site, press “Report” next to the message or on the gig page.",
        ],
      },
      {
        title: "Why a phone number or email is hidden",
        text: [
          "The site hides contact details in conversations. If you pay outside Usta, we cannot return your money or help in a dispute. Details needed for the work itself (a phone number for a business card, for example) belong in the task description when you order.",
        ],
      },
      {
        title: "Trouble signing in",
        text: ["After 10 wrong passwords, sign-in to that account closes for 15 minutes. If you forgot your password, open “Forgot password?” on the sign-in page."],
      },
    ],
  },
  terms: {
    title: "Terms of use",
    sections: [
      {
        title: "About the service",
        text: [
          "Usta helps buyers and sellers find each other and complete a deal. The services are provided by the sellers, not by the platform.",
          "The site is in test mode: payments are not real, and data may be deleted when the test ends.",
        ],
      },
      {
        title: "Your account",
        text: ["You must be at least 18. Give true information, keep your password to yourself and do not create accounts in someone else's name."],
      },
      {
        title: "Orders and payment",
        text: [
          "The buyer pays before the work starts. The platform holds the money and passes it to the seller when the buyer accepts the work, or 3 days after delivery.",
          "The platform fee is 10% of the order. The seller pays it.",
          "An unpaid order is cancelled after 24 hours.",
        ],
      },
      {
        title: "What is not allowed",
        text: [
          "Illegal services and goods, fraud, forged documents and reviews, doing school or university work for someone else, sexual services, incitement to hatred, spam, hacking.",
          "Other people's work under your name. Publish only what you have the rights to.",
          "Payments and deals that bypass the platform.",
        ],
      },
      {
        title: "Rights to the work",
        text: ["Unless both sides agree otherwise, the rights to the finished work pass to the buyer after full payment. The seller may show it in a portfolio if the buyer does not object."],
      },
      {
        title: "Review and suspension",
        text: ["We review services before they are published. We may take down a service or suspend an account that breaks the rules, and we tell you why."],
      },
      {
        title: "Disputes and liability",
        text: [
          "An administrator decides disputes using the conversation and the delivered files. This does not take away anyone's right to go to court.",
          "The law of the Kyrgyz Republic applies.",
        ],
      },
    ],
  },
  refunds: {
    title: "Cancellations and refunds",
    sections: [
      { title: "Before payment", text: ["Either side can cancel. There is nothing to refund."] },
      {
        title: "After payment",
        text: [
          "The seller can cancel until the work is delivered: the buyer gets the full amount back.",
          "The buyer can cancel if the seller missed the deadline: the full amount is returned.",
          "In all other cases, agree in the conversation or open a dispute.",
        ],
      },
      {
        title: "How disputes are decided",
        text: ["The administrator can return the full amount, return a part, or pay the seller. They look at the service description, the task, the conversation and the delivered work."],
      },
      {
        title: "Timing",
        text: [
          "We send the refund right after the decision. When it reaches your card depends on the bank.",
          "Money is not usually returned after an order is completed, so check the work before you accept it.",
        ],
      },
    ],
  },
  privacy: {
    title: "Privacy policy",
    sections: [
      {
        title: "What we store",
        text: [
          "Your email, name and password (protected so that nobody can read it), and your city and profile text if you added them.",
          "Your services, orders, conversations, reviews, reports, uploaded images and payment records. We never see or store card numbers.",
          "Your device's network address (IP) and technical records: for a short time, to stop break-ins and find errors.",
        ],
      },
      { title: "Why", text: ["To run accounts, orders and payments, decide disputes and protect the site. We do not sell data or show ads."] },
      {
        title: "Who can see it",
        text: [
          "Everyone can see names, services and reviews. A conversation is visible to the two sides of the order, and to an administrator when there is a dispute or a report.",
          "The site runs on Vercel's servers and the database on Neon's. Both are in Frankfurt, Germany. Uploaded images open for anyone who knows their address.",
        ],
      },
      { title: "Cookies", text: ["Only the necessary ones: to remember that you are signed in, and your language."] },
      {
        title: "Your rights",
        text: ["You can ask what we store, correct it, or ask us to delete your account: write to support. We must keep records of deals and payments for longer."],
      },
    ],
  },
};
