# Countdown action example

`actions/Countdown.action` defines Goal/Result/Feedback sections:

```
u64 count
---
u64 final
---
u64 remaining
```

`msgc` generates `CountdownGoal`, `CountdownResult`, and `CountdownFeedback`
with message schema ids and a `flesh.Action` implementation. The server
advertises the `countdown` action and streams one feedback value per step;
the client sends goal `3` and prints feedback plus the final result.

From the repository root (with the core checkout loaded via
`flesh workspace add ../flesh`):

```sh
flesh build
./examples/countdown_action/build/server &
./examples/countdown_action/build/client
flesh action list
flesh action info countdown
flesh action call countdown countdown_action.Countdown '{"count": 4}'
```
