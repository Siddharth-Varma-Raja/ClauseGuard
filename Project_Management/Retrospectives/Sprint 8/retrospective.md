Retrium Retrospective, November 20, 2026
Technique: What Went Well, What Didn't go Well
======================================

What Went Well?
---------------
- Documentation Progress (4 votes)
    - The pointers from the previous lecture and the user evaluation were gone through with the team on 15/11 to find where improvements are needed
    - Brendan told the team on 17/11 which technical aspects have to be presented and confirmed
    - Presentation slides were updated by everyone on 19/11
    - The team discussed how technical and non-technical points will be explained in the presentation (19/11)
    - Everyone was told on 18/11 to update the stage branch and pull all updates onto main

- Strategic decisions (3 votes)
    - A migration plan to Google Cloud (GCP) was agreed on 15/11, with a deadline set so the front end and data work could continue in parallel
    - Research on cost and on how the application will work after migration was set as a task (15/11)
    - Changed the plan for the ML model on 17/11: instead of learning on its own, the model will be corrected by users' enhancements, which the admin team will receive
    - Shubham was appointed as the leader for the week at the mentor meeting on 17/11
    - Model integration was planned to follow the migration (15/11)

- Task Completion (4 votes)
    - Prasad and Siddharth completed the full backend migration from Render to GCP, with no remaining dependency on Render or AWS (18/11)
    - The migration plan was extended with code updates, stage failure fixes and the data migration from S3 (AWS) to GCS (GCP) (16/11)
    - Karthik presented the first mobile look on 16/11, took pointers, and the updated mobile version with changes from the user evaluation and professors was ready on 18/11
    - Shubham pushed the chatbot updates to stage for testing (16/11) and started the complete model integration so the application can flag high-risk clauses (18/11)
    - The application was tested on 19/11 to check that all the functionality built so far works

- Team collaboration (4 votes)
    - Five meetings in the week (four team meetings and one mentor meeting), all on Microsoft Teams
    - 92% attendance (23 of 25 possible attendances); all five members at three of the five meetings (17/11, 18/11 and 19/11)
    - Prasad and Siddharth worked together on the migration from planning to completion
    - Pointers on the mobile look were taken from the whole team on 16/11, and changes were decided together


What Didn't Go Well?
--------------------

- Meeting Efficiency (3 votes)
    - Jude was absent on 15/11 and 16/11, so the front-end pair was not complete when the mobile look was presented and the UI tasks were set
    - Evening meetings were late (22:00 on 16/11 and 18/11, 23:00 on 19/11), and the slides were updated only the night before the presentation

- Technical Research Delays (2 votes)
    - The model integration only started on 18/11, so the application does not yet flag high-risk clauses (as of 19/11)
    - The new plan for the ML model needs work that is not yet scoped: users' corrections have to be collected and the admin team needs a way to receive and review them
    - Stage failures had to be fixed during the migration (16/11), and the cost and behaviour of the application after migration have no logged result
    - The chatbot was only pushed to stage on 16/11 and its testing result is not logged
    - No logged update on the rule engine, the mail (draft) generator or lease versioning

- Planning and Documentation Gaps (3 votes)
    - Documents that mention Render or AWS (README, interim report, privacy page) have not been logged as updated now that the migration is finished
    - The full-application test on 19/11 has no recorded results, so it is unclear what passed and what needs fixing
    - The literature review requested by the professors has not started
    - The follow-up to the 24-person study and the 25-user survey has not been logged as backlog items with owners

- Product and Usability Issues (3 votes)
    - Only an initial mobile version exists; the tablet look agreed on 15/11 is not mentioned again
    - No user retest of the changed screens is logged after the mobile and UI changes
    - Presentation preparation (19/11) left little time to fix problems found in the application test

Wrap-Up
=======

Participants gave this retro an average rating of 3.8.