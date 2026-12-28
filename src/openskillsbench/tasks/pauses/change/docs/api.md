# The API

Send and receive JSON. Amounts are whole numbers in the smallest unit of the currency. Dates look
like `2026-03-02`, and months like `2026-03`.

An error has a status of 400 or higher, and an `error` that can be shown to the customer.

## Accounts

| | | |
| --- | --- | --- |
| `POST /accounts` | Staff | Open an account: `name`, `email`, `currency`, `zone`, `region` |
| `GET /accounts` | Staff | Search by `text` |
| `GET /accounts/{account}` | | The account with its credit and its subscription |
| `PUT /accounts/{account}/contact` | | Change `name` and `email` |
| `PUT /accounts/{account}/card` | | Change the `card`, a token of the payment provider |
| `GET`, `PUT /accounts/{account}/address` | | What is printed on invoices |
| `POST /accounts/{account}/close` | | Close the account |
| `POST /accounts/{account}/erase` | Staff | Erase what is personal in a closed account |
| `GET /accounts/{account}/personal-data` | | What we know about the customer |
| `GET /accounts/{account}/invoices` | | All invoices, with the newest first |
| `GET /invoices/{invoice}/document` | | One invoice as text |
| `GET /accounts/{account}/features` | | What the account may use now |
| `POST /accounts/{account}/credits` | Staff | Give credit: `amount`, `reason` |
| `GET /accounts/{account}/history` | Staff | Who did what |
| `GET`, `POST /accounts/{account}/comments` | Staff | Notes for each other |

## Members

| | | |
| --- | --- | --- |
| `GET`, `POST /accounts/{account}/members` | | List, or invite: `email`, `role` |
| `POST /accounts/{account}/members/import` | | Invite everyone in a `file`, as text |
| `DELETE /accounts/{account}/members/{member}` | | Remove someone |
| `PUT`, `DELETE /accounts/{account}/members/{member}/seat` | | Give a seat, or take it back |

## Subscriptions

| | | |
| --- | --- | --- |
| `GET /accounts/{account}/plans` | | What we sell, in the account's currency |
| `POST /accounts/{account}/subscriptions` | | Start: `plan`, `seats`, `coupon` |
| `GET /subscriptions/{subscription}` | | One subscription |
| `PUT /subscriptions/{subscription}/seats` | | Change `seats` |
| `PUT /subscriptions/{subscription}/plan` | | Change `plan` |
| `POST /subscriptions/{subscription}/buy-now` | | End the trial early |
| `POST /subscriptions/{subscription}/cancel` | | End it: `when` is `now` or `end` |
| `POST /subscriptions/{subscription}/keep` | | Undo a cancellation that is planned |
| `POST /subscriptions/{subscription}/pause` | | Pause for some `months`, with a `note` |
| `POST /subscriptions/{subscription}/resume` | | End a pause early |
| `GET /subscriptions/{subscription}/pauses` | | All pauses, with the newest first |
| `GET`, `POST /subscriptions/{subscription}/usage` | | Uploads: `units`, `reference` |

## Programs

| | | |
| --- | --- | --- |
| `GET`, `POST /accounts/{account}/keys` | | List keys, or make one: `name` |
| `DELETE /accounts/{account}/keys/{key}` | | Revoke a key |
| `POST /accounts/{account}/webhooks` | | Get messages at a `url` |
| `DELETE /accounts/{account}/webhooks/{endpoint}` | | Stop them |

## Numbers, for staff

| | | |
| --- | --- | --- |
| `GET /reports/recurring` | | Monthly recurring revenue |
| `GET /reports/churn` | `month` | Customers who left |
| `GET /reports/takings` | `month` | What was paid, and the tax in it |
| `GET /reports/debts` | | Unpaid invoices by age |
| `GET /reports/pauses` | `month` | Pauses that started, and the fees for them |
| `GET /reports/uploads` | `month` | Who uploads the most |
| `GET /exports/subscriptions` | | A file for spreadsheets |
| `GET /exports/invoices` | `month` | A file for spreadsheets |
