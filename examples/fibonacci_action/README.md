# Fibonacci action example

`actions/Fibonacci.action` defines Goal/Result/Feedback sections:

```
u64 order
---
u64 value
---
u64 index
u64 value
```

`msgc` generates `FibonacciGoal`, `FibonacciResult`, and `FibonacciFeedback`
with message schema ids and a `flesh.Action` implementation. The server
advertises the `fibonacci` action, streams `(index, value)` feedback for each
Fibonacci number up to `order`, and returns the final value. The client
declares a `u64` parameter `n` (default `6`), uses it as the goal `order`, and
prints feedback plus the final value (`8` by default).

From the repository root (with the core checkout loaded via
`flesh workspace add ../flesh-core`):

```sh
flesh build
./examples/fibonacci_action/build/server &
./examples/fibonacci_action/build/client
flesh action list
flesh action info fibonacci
flesh action call fibonacci fibonacci_action.Fibonacci '{"order": 8}'

# override the client's n parameter (default 6); --param may appear
# before or after the package/node
flesh run --param n=10 fibonacci_action client
flesh run fibonacci_action client --param n=10
```
