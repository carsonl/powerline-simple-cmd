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
may show a configurable `placeholder` while the command runs. A cached
successful result remains visible during refresh and command failures until
`max_age` expires. A successful command with empty output intentionally hides
the segment. Powerline must render again to display a new result; a daemon by
itself cannot force Bash to redraw its prompt or status line. `timeout` limits
each execution in seconds (default 2).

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
    "max_age": 300,
    "placeholder": "🐳 ⌛",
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

Pass `files` to check explicit paths, or set `files_from_env` to an environment
variable containing one or more paths separated by the platform path separator
(`:` on Linux and macOS). This works with multi-file `KUBECONFIG` values. When
`files_from_env` is set, `files` supplies fallback paths if the variable is
missing or empty. Paths expand `~` using the requesting environment's `HOME`;
relative paths resolve from the segment's working directory. Changed file
metadata starts a refresh on that render. Polling occurs during normal
Powerline renders; there is no event watcher. To show the previous value during
a Kubernetes refresh, use `async_` and `max_age`:

```json
{
  "function": "powerlinesimplecmd.segments.simplecmd.cmd",
  "args": {
    "command": "kubectl config current-context",
    "files_from_env": "KUBECONFIG",
    "files": ["~/.kube/config"],
    "async_": true,
    "refresh_interval": 2,
    "max_age": 30,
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
| `files` | none | Watched paths, or fallback paths when `files_from_env` is set |
| `files_from_env` | none | Environment variable name(s) with path list(s) |
| `files_fallback` | none | Optional explicit fallback overriding `files` |
| `placeholder` | none | Output displayed while async data is unavailable |
| `loading_placeholder` | none | Alias for `placeholder` |
| `env` | none | Environment overrides for the command |

Refresh and file checks happen only when Powerline requests a render. For
continuous updates configure the host status renderer's own refresh interval.
