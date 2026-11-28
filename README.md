## Powerline simple command segment

A small Powerline segment that runs a command and displays its output. The
original configuration remains supported: the segment runs the command for
each render, strips trailing newlines and uses the `window` highlight group.

```json
{
  "function": "powerlinesimplecmd.segments.simplecmd.cmd",
  "args": {"command": "printf 'hello\\n'"},
  "priority": 50
}
```

### Caching and asynchronous refresh

Set `refresh_interval` to share a result between segments in the same
Powerline process. `max_age` bounds how long an old result may be displayed.
Set `async_` to `true` to run refreshes in a background thread; the first render
may be blank while the command runs. Powerline must render again to display the
new result. A daemon by itself cannot force Bash to redraw its prompt or status
line. `timeout` limits each execution in seconds (default 2).

The cache is process-local, so segments rendered by one Powerline instance
share results when their command, working directory, and environment match.
Separate Powerline processes do not share cache entries. Shell integrations
that provide `env` or `environment` in `segment_info` are used to isolate
requesting shell contexts; otherwise the process environment is used. Explicit
`env` arguments override those values.

```json
{
  "function": "powerlinesimplecmd.segments.simplecmd.cmd",
  "args": {
    "command": "docker ps --format '{{json .}}' | jq -s '{running: length}'",
    "json_field": "running",
    "async_": true,
    "timeout": 2,
    "refresh_interval": 2,
    "max_age": 10,
    "highlight_groups": ["docker_status"]
  },
  "priority": 50
}
```

### Sharing JSON results between segments

Use exactly the same command and cache settings for each segment, and select
different `json_field` paths. Each segment may set its own highlight group and
Powerline priority. JSON arrays can be selected with numeric path components.

```json
[
  {"function": "powerlinesimplecmd.segments.simplecmd.cmd", "args": {
    "command": "my-status --json", "json_field": "running",
    "refresh_interval": 2, "async_": true, "highlight_groups": ["docker_running"]
  }, "priority": 60},
  {"function": "powerlinesimplecmd.segments.simplecmd.cmd", "args": {
    "command": "my-status --json", "json_field": "stopped",
    "refresh_interval": 2, "async_": true, "highlight_groups": ["docker_stopped"]
  }, "priority": 40}
]
```

### File based invalidation

Pass `files` to check file metadata on each render. A changed or missing file
invalidates that command's cached result. Polling occurs during normal Powerline
renders; there is no event watcher. This supports a synchronous kubeconfig
lookup that updates immediately on the next render:

```json
{
  "function": "powerlinesimplecmd.segments.simplecmd.cmd",
  "args": {
    "command": "kubectl config current-context",
    "files": ["~/.kube/config"],
    "refresh_interval": 3600,
    "timeout": 2,
    "highlight_groups": ["kubernetes_context"]
  },
  "priority": 50
}
```

The kubeconfig namespace can be rendered by a second command using
`kubectl config view --minify -o json` and a JSON field selector. Configure the
command or a wrapper script to omit the `default` namespace; this package does
not impose Kubernetes formatting or styling. Keep emoji, counts, spacing, Docker
colors (including `darkestblue`) and the default namespace hiding in the
existing `gs-*-status.sh` scripts.

### Arguments

| Argument | Default | Purpose |
| --- | --- | --- |
| `command` | `/bin/echo None` | Shell command to run |
| `highlight_groups` | `['window']` | Powerline highlight groups |
| `timeout` | `2` | Maximum command runtime in seconds |
| `refresh_interval` | `0` | Cache lifetime and refresh interval in seconds |
| `max_age` | refresh interval | Maximum permitted age for stale output |
| `async_` | `false` | Refresh cached output in a background thread |
| `json_field` | none | Dot-separated JSON key/index path |
| `files` | none | Paths whose metadata invalidates the cache |
| `env` | none | Environment overrides for the command |

Refresh and file checks happen only when Powerline requests a render. For
continuous updates configure the host status renderer's own refresh interval.
