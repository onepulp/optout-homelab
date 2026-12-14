# Field Guide: Handling Data Broker Edge Cases

1. **Site won't load on home Wi-Fi**
   - AdGuard Home (`http://10.0.0.223`) or Pi-hole blocks many ad-tech/data-broker domains.
   - Pause AdGuard protection for 5–15 minutes or temporarily enable **Secure DNS (DoH)** in your browser.

2. **Cloudflare "Verify you are human" loop (`?__cf_chl_rt_tk=...`) or "Sorry, you've been blocked"**
   - Strip `?__cf_chl_rt_tk=...` and reload the clean URL.
   - Disable browser blockers (uBlock Origin, Brave Shields), VPN, or iCloud Private Relay for that tab, and ensure cookies are allowed.
   - If a site still blocks you with *"Sorry, you've been blocked"*, click **Demands ID** to move it out of your Manual Web Queue.

3. **Form asks for a "Page / Listing URL to redact"**
   - Search your name (`Barry Schiller`, `Belfast, ME`) directly on that broker's website.
   - If a listing appears, copy its URL from the address bar and paste it into the form.
   - If **no listing appears**, they have no public record on you—click **Mark Form Sent** on the dashboard.

4. **Form says "Check your email to verify"**
   - Check your **`DataBroker`** label in Gmail right away (many verification links expire in 1–24 hours).
   - Only click the link if it points to that broker's own website.

5. **Form demands Photo ID, SSN, DOB, phone number, or street address**
   - Never upload an ID or enter extra sensitive details—close the tab and click **Demands ID** on the dashboard.

6. **"Check Form Fields" says `403 Forbidden`**
   - Expected for WAF-protected broker forms; open the form link directly in your browser.
