# AddTwoInts service example

This example shows a `.srv` service definition, a typed service server and a
typed service client.

- `services/AddTwoInts.srv` defines `int64 a`, `int64 b` -> `int64 sum`.
  `flesh check`/`flesh build` compile it into
  `build/generated/add_two_ints.blood`.
- `server` advertises the `add_two_ints` service through the node control port
  and discovery metadata.
- `client` discovers the server, calls it with `(2, 3)`, and prints the sum.

Build from this repository root with the core workspace loaded:

```sh
flesh workspace add ../flesh-core
flesh build
```

Run the server and client in separate terminals:

```sh
./examples/add_two_ints/build/server
./examples/add_two_ints/build/client
```

Use the CLI to inspect and call the service while the server is running:

```sh
flesh service list
flesh service type add_two_ints
flesh service info add_two_ints
flesh service call add_two_ints add_two_ints.AddTwoInts '{"a": 4, "b": 6}'
```

Use `FLESH_ROBOT_ID`, `FLESH_CONTROL_PORT`, `FLESH_BULK_PORT` and
`FLESH_DISCOVERY_PORT` to run alongside other nodes.
