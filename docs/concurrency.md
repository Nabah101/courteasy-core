# Concurrent bookings

Two members can submit the same court and time before either sees the other's
reservation. In the first parallel test both transactions held compatible
shared locks on the court. The participant locks protected different users,
so both inserts could reach the PostgreSQL GiST exclusion check together.
Each transaction could then wait for the other to finish. PostgreSQL detected
a deadlock and aborted one request before the API could return a booking conflict.

The API now locks the court row with `SELECT ... FOR UPDATE` before locking
member rows in ascending ID order. Requests for the same court take turns.
The database exclusion constraint remains authoritative. It rejects the second
overlapping insert with SQLSTATE `23P01`, which the API maps to HTTP 409.
Half-open intervals allow a new booking to start when the previous one ends.
Participant locks also protect quotas and prevent simultaneous play on different courts.

In `tests/test_bookings.py`, two API requests use different members and separate
PostgreSQL connections. A barrier releases both requests together. Each of five
runs must produce one HTTP 201, one HTTP 409 and exactly one stored booking.
Separate tests exercise the constraint directly and verify the API message
and adjacent slots.
