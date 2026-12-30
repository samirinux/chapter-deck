# Frameworks: what the labs run on

One spec uses one framework, in `setup.framework`. The script sets the command that the reader runs for `pytest`,
`jupyter` and `docker`: leave out `check_command`.

| Framework | Choose it when | The reader needs |
|---|---|---|
| `plain` | nothing else fits better. It is also the choice if another tool isn't ready | the language only |
| `pytest` | the chapter is about Python and tests, or the reader uses pytest | pytest |
| `jupyter` | the chapter is about data, plots or numbers, or the reader wants to see each step | JupyterLab |
| `docker` | the chapter is about services that work together: databases, queues, networks, deployment | Docker, running |
| `written` | the chapter has nothing to run | nothing |

`python3 LABS tools --folder chapter-labs` runs each tool once, and says if it works. It looks on `PATH` and in
`chapter-labs/.venv`. If a tool isn't ready, it prints the command that installs it. **Never install a tool yourself:**
give the reader the command, or offer `plain`.

## `plain`

`check_command` is one command with the standard test tool, such as `python3 -m unittest test_shop`, `node --test` or
`go test`.

## `pytest`

- The command is `python3 -m pytest -q`.
- The starter must fail because **a test fails**. A test file that can't be imported is not a failed test, and `verify`
  refuses it. So a `small-build` starter has every name that the tests import.
- Each copy gets an empty `pytest.ini`, so that the settings of a project around the labs don't change the result. If a
  lab needs settings, write your own `pytest.ini`.

## `jupyter`

- Each lab has exactly one notebook (`.ipynb`). The solution is a notebook with the same name.
- The check is in the last cells, as `assert` lines with a message that helps. The command is
  `jupyter execute <notebook>`: it runs every cell from the top and stops at the first error.
- Write the notebook as JSON, with `"outputs": []` and `"execution_count": null` in every code cell. `check` refuses
  saved outputs, because they could show the answer.
- Put a short text cell before each code cell. Its text is part of the lab, so it follows the same language rules.
- In a guided notebook, `see` is text that a cell prints or returns. A plot can't be checked: also print a number.

## `docker`

Write a `compose.yaml` in each lab, with a service named **`check`**. The command is
`docker compose up --build --exit-code-from check`: the exit code of `check` is the result. When any container stops,
Compose stops all of them, so `check` must be the only service that ends. Let it wait for the others with `depends_on`
and `condition: service_healthy`. In a guided lab, `check` runs the demo and prints what the reader will see.

```yaml
services:
  check:
    image: python:3.13-slim
    command: ["python", "/lab/check.py"]
    volumes: ["./:/lab"]
    depends_on:
      db: {condition: service_healthy}
  db:
    image: postgres:17
    environment: {POSTGRES_PASSWORD: lab}
    healthcheck: {test: ["CMD", "pg_isready", "-U", "postgres"], interval: 1s, retries: 30}
```

`verify` starts containers on the reader's machine, so a lab may only do little. `verify` reads the settings before it
starts anything, and refuses:

- an image that is not in `setup.images`, also in a Dockerfile (`FROM`, `COPY --from`). Write each image with a fixed
  version, and never with a variable;
- a folder outside the lab, and `build` from outside the lab;
- a port without `127.0.0.1:` in front, such as `"8080:80"`. Write `"127.0.0.1:8080:80"`;
- a volume or network that is `external`, or has its own `name`, `driver` or options;
- `env_file`, `extends`, `include`, a second Compose file, and a `name:` for the project: each copy gets its own;
- `privileged`, `network_mode`, `pid`, `cap_add`, `devices`, `container_name`, `secrets`, and every other setting that a
  lab doesn't need.

Each run is a project of its own, and `verify` always removes its containers, its volumes and the images it built.
Downloaded images stay. The sheet gives the reader `docker compose down -v` to clean up their own copy.

## `written`

There is no code and no command. Leave out `setup.language` and `setup.version_command`. Give the reader a
`worksheet.md` with the case, the questions and space for answers. `verify` has nothing to run, so check each model answer
against its `self_check` list yourself.
