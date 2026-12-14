# Field Guide: Handling Data Broker Edge Cases

1. **Why only ~20 letters & ~20 forms appear at a time (out of 962 brokers)**
   - The daily runner limits each run to **20 new email requests** and **20 new web forms** (`FDB_AUTO_LIMIT=20`) so your Gmail account isn't flagged for bulk sending and your Manual Web Queue stays manageable.
   - Brokers are pulled from official state registries (California, Oregon, Texas) **without** searching for your data first—so many won't actually have a record on you, or may be regional (e.g., another state's residents only). If a form doesn't apply to you or has no record on you, click **Mark Form Sent** to clear it.

2. **Site won't load on home Wi-Fi**
   - AdGuard Home (`http://10.0.0.223`) or Pi-hole blocks many ad-tech/data-broker domains.
   - Pause AdGuard protection for 5–15 minutes or temporarily enable **Secure DNS (DoH)** in your browser.

3. **Cloudflare "Verify you are human" loop (`?__cf_chl_rt_tk=...`) or "Sorry, you've been blocked"**
   - Strip `?__cf_chl_rt_tk=...` and reload the clean URL.
   - Disable browser blockers (uBlock Origin, Brave Shields), VPN, or iCloud Private Relay for that tab, and ensure cookies are allowed.
   - If a site still blocks you with *"Sorry, you've been blocked"*, click **Demands ID** to move it out of your Manual Web Queue.

4. **Form asks for a "Page / Listing URL to redact"**
   - Search your name (`Barry Schiller`, `Belfast, ME`) directly on that broker's website.
   - If a listing appears, copy its URL from the address bar and paste it into the form.
   - If **no listing appears**, they have no public record on you—click **Mark Form Sent** on the dashboard.

5. **Form says "Check your email to verify"**
   - Check your **`DataBroker`** label in Gmail right away (many verification links expire in 1–24 hours).
   - Only click the link if it points to that broker's own website.

6. **Form demands Photo ID, SSN, DOB, phone number, or street address**
   - Never upload an ID or enter extra sensitive details—close the tab and click **Demands ID** on the dashboard.

7. **"Check Form Fields" says `403 Forbidden`**
   - Expected for WAF-protected broker forms; open the form link directly in your browser.
