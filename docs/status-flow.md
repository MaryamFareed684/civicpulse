# Case status flow

Source: `docs/contracts/contracts.md`, section 7. The AI only suggests; a human always makes the status change.

```mermaid
stateDiagram-v2
    [*] --> reported: citizen submits report
    reported --> verified: officer or admin
    reported --> rejected: officer or admin, note required
    rejected --> reported: admin only, note required
    verified --> assigned: officer or admin, assigned_to must be set
    assigned --> in_progress: officer, admin, or volunteer for emergency only
    in_progress --> resolved: officer or admin, after photo required
    resolved --> in_progress: officer or admin reopens, note required
```

## Transition rules

| From | To | Who | Condition |
|---|---|---|---|
| reported | verified | officer, admin | none |
| reported | rejected | officer, admin | note is required |
| rejected | reported | admin | note is required (undo a wrong rejection) |
| verified | assigned | officer, admin | `assigned_to` is set |
| assigned | in_progress | officer, admin, volunteer (emergency cases only) | none |
| in_progress | resolved | officer, admin | `resolution.after_photo_url` is set |
| resolved | in_progress | officer, admin | reopening, note is required |

Any other move returns the standard error `invalid_status_transition`. Every successful move is saved as a CaseEvent.