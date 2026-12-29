# AttendVision 3

Run start.bat on Windows for the local installation. Enter your own administrator email and a password of at least 8 characters on the first run. The browser opens after setup. Close the server with Ctrl+C.

Use start.bat neon to explicitly select the linked PostgreSQL database instead. Each database has its own accounts. This choice does not migrate records or host the server. Automatic application snapshots are off. A database provider may retain its own recovery history.

Create your lecturer, schedule a class and add the students' names, roll numbers and unique 10-character college IDs. Generate a registration link for that class, then verify each student's identity and approve enrollment. A localhost link is only usable on the same computer.

See NEARBY.md for phone setup. Local encryption and signing credentials are in private/. Never share that directory or .env.local.
