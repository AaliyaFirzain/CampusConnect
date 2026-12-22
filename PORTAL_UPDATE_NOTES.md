# CampusConnect Portal Update

## What changed
- `/app` now displays a Student Portal and Admin Portal selection screen.
- `/app/login/student` displays the student sign-in form.
- `/app/login/admin` displays the admin sign-in form.
- The login page checks that the selected portal matches the authenticated account role.
- `/app/student` is a student-only route protected by the existing role-based authentication.
- The student dashboard uses the existing APIs to show upcoming events, clubs and the student's own registrations, and lets students register for events.
- The existing admin dashboard template and admin APIs were left in place.

## Safety
This is a separate working copy. The original uploaded ZIP and deployed Render website were not changed.

## Test status
- Python source compilation passed.
- JavaScript syntax checks passed.
- Pytest discovered 7 tests, all skipped by the project's current test configuration.
- Flask route rendering could not be exercised in this environment because Flask is not installed here. Install `requirements.txt` before running the app locally and test both portal flows against a development database.

## Important deployment note
Do not replace the live Render deployment until the updated copy has been tested with a development database and both student/admin accounts. The Student Portal expects student accounts to have matching rows in the `Students` table.
