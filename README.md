# AttendVision 3

Run start.bat on Windows for the local installation. Enter your own administrator email and a password of at least 8 characters on the first run. The browser opens after setup. Close the server with Ctrl+C.

Use start.bat neon to explicitly select the linked PostgreSQL database instead. Each database has its own accounts. This choice does not migrate records or host the server. Automatic application snapshots are off. A database provider may retain its own recovery history.

Create your lecturer, schedule a class and add the students' names, roll numbers and unique 10-character college IDs. Generate a registration link for that class, then verify each student's identity and approve enrollment. A localhost link is only usable on the same computer.

See NEARBY.md for phone setup. Local encryption and signing credentials are in private/. Never share that directory or .env.local.

## Hybrid registration and private test links

In Registration links, select the class and choose Hybrid (default) or Manual.
Before students submit, confirm consent and upload a verified college portrait for
each student who should qualify for automatic approval. Use an independent college
record. The app keeps an encrypted reference vector for up to seven days and clears
it on submission. A reference upload does not approve an existing submission.

Hybrid checks all five views against the reference (minimum cosine similarity
0.60 per view) and checks duplicates. The threshold is a starting setting and
needs validation with your cameras. Missing or uncertain references require
lecturer review. Resolve duplicate records before approving. The browser blink and
smile prompts are guidance and cannot prove liveness. Reset revokes the test link
and removes the registration. No OTP is needed.

### Enable email

Enter each student's email in Students. Create private/mail.env on the server
(or use process environment variables). Replace these example values, keep
credentials out of Git, and restart the server.

```
AV_PUBLIC_URL=https://attendance.example.edu
AV_SMTP_HOST=smtp.example.edu
AV_SMTP_PORT=587
AV_SMTP_FROM=attendance@example.edu
AV_SMTP_USER=attendance@example.edu
AV_SMTP_PASSWORD=replace-with-mail-provider-credential
```

The URL must already serve this app over HTTPS on student phones. Setting the
variable does not publish the app. Port 587 uses STARTTLS and 465 uses TLS.
Approval triggers an email attempt after the database commit. Refresh submissions
to see the result. Mail server acceptance does not guarantee inbox delivery.
After fixing missing settings or delivery errors, use New test link & resend.
This invalidates the previous link. Share the copied link only with that student.
The link expires after 24 hours or when enrollment expires, whichever comes first.
The selfie check neither stores the test image nor records attendance.
