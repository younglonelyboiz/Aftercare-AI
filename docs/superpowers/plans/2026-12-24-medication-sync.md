# Medication synchronization and history

Read persisted medication logs for the selected patient in PatientDashboard. Refresh after successful medication/check-in API writes, with cancellation of stale reads. Pass logs to Check-in and History. Saved doses appear checked and disabled, while draft selections remain editable. Show recorded medication usage with planned and actual times, loading/error/empty states, using existing UI classes. Keep medication recording separate from check-in submission.

Verification: frontend production build and lint; inspect persisted-dose mapping and refresh after partial saves.
