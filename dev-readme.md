
# Development

## How-to-run

### Step-by-step
```bash
# 1. Activate the venv
cd '<project-root-dir>/ailine'  # cd in to location if needed
source .venv/bin/activate       # activate the venv

# 2. Do an "editable install"
pip install -e .

# 3. In one terminal tab run:
clear && textual console -x SYSTEM -x EVENT -x DEBUG -x WORKER
# (refer to the docs for the possible -x (exclusion) values)

# 4. 
# Run with Debugging ON (print logs )
clear && textual run --dev ailine.app:Ailine
```

## Alternative how-to-run
Alternatively, if you do not wish to enable the --dev flag, you should simply be able to call...

`ailine`

...after enabling the 'editable install' feature (refer to point 2 in the step-by-step)

### Side-note: "What is 'ailine'"?
'ailine' (AI-line) is the codename for the application, and is used as it allows us to avoid having to rename large swathes of the code if we ever decide to change the user-facing name (currently 'Suzi').

# Testing

Uses pytest for testing.

## pytest-watcher

Super useful for when you're focused on a specific test. Will re-run whenever specified files change

```
ptw . "tests/test_background_process.py::test_single_simple_run[extreme-chaos]"
    ^ dir/file to watch      ^ file             ^ func             ^ variant   
```

## Interactive Tests

Certain tests are 'interactive' in the sense that at the end of the test you will be prompted whether you would like to launch a harlequin instance to inspect the state of the (ephemeral) database post-testing, before cleanup.

By default you will not be prompted. To use interactive mode, set 
`INTERACTIVE_TEST_MODE=1` in your os env variables, or alternatively simply run
`INTERACTIVE_TEST_MODE=1 pytest "your/test/here.py"`
