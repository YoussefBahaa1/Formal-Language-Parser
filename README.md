# Languages & Compilation - Recursive Descent Parser

This project contains a Python implementation of a lexer + recursive descent parser for a small statement language with:

- Assignments
- `while` loops
- Arithmetic expressions (`+`, `-`, `*`, `/`)
- Relational operators (`==`, `!=`, `<`, `<=`)

The parser accepts both complete sentences and sentential forms with non-terminal placeholders such as `<Expr>`.

## Requirements

- Python 3.8+ (no external packages required)

## Run

```bash
python3 solution.py examples/valid_program.txt
```

## Output behavior

- Prints `ok` for a valid complete sentence.
- Prints `OK` for a valid sentential form (contains non-terminal placeholders).
- Prints a detailed lexical or syntax error otherwise.