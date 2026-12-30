# Frameworks: what the labs run on

One spec uses one framework, in `setup.framework`. The script sets the command that the reader runs for `pytest`,
`jupyter` and `docker`: leave out `check_command`.

| Framework | Choose it when | The reader needs |
|---|---|---|
| `plain` | nothing else fits better. It is also the choice if another tool isn't ready | the language only |
| `pytest` | the chapter is about Python and tests, or the reader uses pytest | pytest |
| `jupyter` | the chapter is about data, plots or numbers, or the reader wants to see each step | JupyterLab |
| `docker` | the chapter is about services that work together: databases, queues, networks, deployment | Docker with Compose 2.30 or newer, running |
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
`docker compose up --build --exit-code-from check`: the exit code of `check` is the result. On the lab sheet it also
has `-p <project> -f compose.yaml`, so that no variable in the reader's shell and no file in the folder can pick
another project or Compose file. When any container stops, Compose stops all of them, so `check` must be the only service that ends. Let it wait for the others with `depends_on`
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

`verify` starts containers on the reader's machine, so a lab may only do little. It reads the settings before it starts
anything, first as the file writes them and then as Docker fills them in. `render` reads them the same way, and writes
nothing if they are refused. Refused:

- an image that is not in `setup.images`, also in a Dockerfile (`FROM`, `COPY --from`). Write each image with a fixed
  version, and never with a variable;
- a folder outside the lab, and `build` from outside the lab;
- a port without `127.0.0.1:` in front, such as `"8080:80"`. Write `"127.0.0.1:8080:80"`;
- a volume or network that is `external`, or has its own `name`, `driver` or options;
- a name in `environment` or in `build.args` with no value, such as `- API_KEY`: it would take the reader's own. Write
  `- API_KEY=lab`;
- `env_file`, `label_file`, `profiles`, `privileged`, `network_mode`, `pid`, `cap_add`, `devices`, `container_name`,
  `secrets`, and every other setting that a lab doesn't need;
- in the lab folder: a link, a `.env` file, or a second Compose file.

The text of `compose.yaml` has stricter rules, because some settings can't be seen after Docker reads it:

- no `$`, because Compose fills `$NAME` from the reader's shell. Write `$$` for a dollar sign;
- no backslash, and no YAML tag such as `!!str` or `!reset`. Put a command that needs `\n` in a script file;
- never the words `env_file`, `label_file`, `extends` or `include`, also not in a comment;
- one YAML document: no `---` or `...` line;
- plain UTF-8, without a byte order mark;
- no `name:` for the project: each copy gets its own.

`render` and `verify` need Docker Compose 2.30 or newer to read the settings. Docker need not run for that: `render`
then writes the lab sheet, and `verify` says that the labs were not tested.

Each run is a project of its own, and `verify` always removes its containers, its volumes and the images it built. To
do that, it reads a copy of the checked `compose.yaml`, saved above the lab folder, so what a container writes in the
lab folder does not change what is removed. Downloaded images stay. On Linux, files that a container makes can belong
to root: `verify` then can't delete its temporary copy, and prints where it is. The result still counts.

The sheet gives the reader a `down -v` command to clean up their own copy. It has no `-f` and needs no folder, so
Compose reads no file, and removes what belongs to the project.

## `written`

There is no code and no command. Leave out `setup.language` and `setup.version_command`. Give the reader a
`worksheet.md` with the case, the questions and space for answers. `verify` has nothing to run, so check each model answer
against its `self_check` list yourself.
