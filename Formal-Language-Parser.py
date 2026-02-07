import sys, tokenize, io;

'''
Grammar in BNF:

<StmtList>   ::= <Stmt> <StmtList> | ""
<Stmt>       ::= <Assignment> | <WhileLoop>
<Assignment> ::= <Identifier> "=" <Expr> ";"
<WhileLoop>  ::= "while" "(" <Condition> ")" "{" <StmtList> "}"
<Condition>  ::= <Expr> <RelOp> <Expr>
<RelOp>      ::= "==" | "!=" | "<" | "<="
<Expr>       ::= <Term> <ExprTail>
<ExprTail>   ::= "+" <Term> <ExprTail> | "-" <Term> <ExprTail> | ""
<Term>       ::= <Factor> <TermTail>
<TermTail>   ::= "*" <Factor> <TermTail> | "/" <Factor> <TermTail> | ""
<Factor>     ::= <Identifier> | <Number> | "(" <Expr> ")"
<Identifier> ::= "_" <AlphaNum>
<Number>     ::= <Sign> <Digits> | <Digits>
<Sign>       ::= "+" | "-"
'''

'''
Grammar in BNF or EBNF:

<Program>   ::= { <Stmt> }
<Stmt>      ::= <Assignment> | <WhileLoop>
<Assignment>::= <Identifier> "=" <Expr> ";"
<WhileLoop> ::= "while" "(" <Expr> <RelOp> <Expr> ")" "{" { <Stmt> } "}"
<RelOp>     ::= "==" | "!=" | "<" | "<="
<Expr>      ::= <Term> { ("+" | "-") <Term> }
<Term>      ::= <Factor> { ("*" | "/") <Factor> }
<Factor>    ::= <Identifier> | <Number> | "(" <Expr> ")"
<Identifier>::= "_" <AlphaNum>
<Number>    ::= [ <Sign> ] <Digits>
<Sign>      ::= "+" | "-"
'''

class Token:
    def __init__(self, kind, value, start, end, index=None):
        self.kind = kind      # e.g. 'ID', 'NUM', 'WHILE'
        self.value = value    # original lexeme
        self.start = start    # (line, column)
        self.end = end        # (line, column)
        self.index = index    # position in the cleaned token stream

    def __repr__(self):
        return f"Token({self.kind!r}, {self.value!r}, {self.start}, {self.end}, {self.index})"
    

class ParseError(Exception):
    def __init__(self, nonterminal, token, expected_kinds=None):
        """
        nonterminal:    name of non-terminal where error occurred, e.g. 'Expr'
        token:          Token object at which error was detected
        expected_kinds: list of expected token kinds or descriptive strings
                        e.g. ['LPAREN'] or ['keyword "while" or identifier starting with "_"']
        """
        self.nonterminal = nonterminal
        self.token = token
        self.expected_kinds = expected_kinds or []
        super().__init__(self.__str__())

    def _display_kind(self, kind):
        """
        Convert an internal token kind for a user friendly display.
        punctuation/operators: show the actual symbol, e.g. "(".
        ID/NUM: show 'identifier' / 'number' and the actual text.
        EOF: show 'end of file'.
        NONTERM_*: show the <NonTerminal> placeholder if possible.
        If 'kind' is a descriptive string (for lexical errors), return it.
        """

        if " " in kind or '"' in kind or "'" in kind:
            return kind
        
        base = {
            "LPAREN": '"("',
            "RPAREN": '")"',
            "LBRACE": '"{"',
            "RBRACE": '"}"',
            "SEMI":   '";"',
            "ASSIGN": '"="',
            "PLUS":   '"+"',
            "MINUS":  '"-"',
            "STAR":   '"*"',
            "SLASH":  '"/"',
            "EQEQ":   '"=="',
            "NEQ":    '"!="',
            "LT":     '"<"',
            "LE":     '"<="',
            "WHILE":  "while",
            "ID":     "identifier",
            "NUM":    "number",
            "EOF":    "end of file",
        }

        # Add placeholders if the global mapping exists
        try:
            for name, k in _PLACEHOLDER_KIND.items():
                base.setdefault(k, f"<{name}>")
        except NameError:
            pass

        return base.get(kind, kind)

    def __str__(self):
        # position in token stream
        idx = self.token.index if self.token and self.token.index is not None else "?"
        # position in source file
        if self.token and self.token.start is not None:
            line, col = self.token.start
            loc_str = f"token {idx} (line {line}, column {col})"
        else:
            loc_str = f"token {idx}"

        # Expected terminals
        if not self.expected_kinds:
            expected_str = "no specific terminal set"
        elif len(self.expected_kinds) == 1:
            expected_str = self._display_kind(self.expected_kinds[0])
        else:
            displayed = [self._display_kind(k) for k in self.expected_kinds]
            expected_str = "one of " + ", ".join(displayed)

        # Found token: use actual lexeme where possible
        if not self.token:
            found_str = "UNKNOWN"
        else:
            if self.token.kind == "EOF":
                found_str = "end of file"
            elif self.token.kind in ("ID", "NUM"):
                # identifier or number and the actual text
                found_str = f'{self._display_kind(self.token.kind)} "{self.token.value}"'
            elif self.token.value:
                # punctuation / operators / placeholders: show actual text
                found_str = f'"{self.token.value}"'
            else:
                # fallback to kind name
                found_str = self.token.kind

        # Format for lexical vs parsing errors
        if self.nonterminal == "Lexer":
            prefix = "Lexical error"
        else:
            prefix = f"Syntax error while parsing the non-terminal <{self.nonterminal}>"


        return (
            f"{prefix} at {loc_str}:\n"
            f"Expected {expected_str}\n"
            f"Found {found_str}"
        )


# Map placeholder names (inside < ... >) to token kinds for sentential form recognition.
_PLACEHOLDER_KIND = {
    "StmtList":   "NONTERM_STMTLIST",
    "Stmt":       "NONTERM_STMT",
    "Assignment": "NONTERM_ASSIGNMENT",
    "WhileLoop":  "NONTERM_WHILELOOP",
    "Condition":  "NONTERM_CONDITION",
    "RelOp":      "NONTERM_RELOP",
    "Expr":       "NONTERM_EXPR",
    "ExprTail":   "NONTERM_EXPRTAIL",
    "Term":       "NONTERM_TERM",
    "TermTail":   "NONTERM_TERMTAIL",
    "Factor":     "NONTERM_FACTOR",
    "Identifier": "NONTERM_IDENTIFIER",
    "Number":     "NONTERM_NUMBER",
    "Sign":       "NONTERM_SIGN",
}


def build_tokens(tokList):
    tokens = []
    i = 0
    n = len(tokList)
    logical_index = 0   # position in the cleaned token stream

    while i < n:
        t = tokList[i]
        ttype = t.type
        s = t.string

        # Skip encoding, newlines, indentation, endmarker.
        if ttype in (
            tokenize.ENCODING,
            tokenize.NL,
            tokenize.NEWLINE,
            tokenize.INDENT,
            tokenize.DEDENT,
            tokenize.ENDMARKER,
        ):
            i += 1
            continue

        # 1) Handle non-terminal placeholder tokens.
        if s == "<" and ttype == tokenize.OP:
            # Expect: <NAME>
            if i + 2 < n:
                t_name = tokList[i + 1]
                t_gt = tokList[i + 2]
                if t_name.type == tokenize.NAME and t_gt.type == tokenize.OP and t_gt.string == ">":
                    placeholder_name = t_name.string
                    kind = _PLACEHOLDER_KIND.get(placeholder_name)
                    if kind is not None:
                        start = t.start
                        end = t_gt.end
                        value = f"<{placeholder_name}>"
                        tokens.append(Token(kind, value, start, end, logical_index))
                        logical_index += 1
                        i += 3
                        continue
            # If it didn't match the pattern <NAME>, fall through and treat '<' as normal operator.

        # 2) Handle terminal tokens.
        if ttype == tokenize.NAME:
            # 'while' keyword or identifier starting with '_'
            if s == "while":
                kind = "WHILE"
            elif s.startswith("_"):
                kind = "ID"
            else:
                # lexical error
                raise ParseError(
                    nonterminal="Lexer",
                    token=Token("BADNAME", s, t.start, t.end, logical_index),
                    expected_kinds=['keyword "while" or identifier starting with "_"'],
                )

        elif ttype == tokenize.NUMBER:
            # Any NUMBER
            kind = "NUM"

        elif ttype == tokenize.OP:
            # Operators and punctuation
            op_map = {
                "(": "LPAREN",
                ")": "RPAREN",
                "{": "LBRACE",
                "}": "RBRACE",
                ";": "SEMI",
                "=": "ASSIGN",
                "+": "PLUS",
                "-": "MINUS",
                "*": "STAR",
                "/": "SLASH",
                "==": "EQEQ",
                "!=": "NEQ",
                "<": "LT",
                "<=": "LE",
            }
            kind = op_map.get(s)
            if kind is None:
                # lexical error
                raise ParseError(
                    nonterminal="Lexer",
                    token=Token("BADOP", s, t.start, t.end, logical_index),
                    expected_kinds=['one of the punctuations/operators: "(", ")", "{", "}", ";", "=", "+", "-", "*", "/", "==", "!=", "<", "<="'],
                )
        else:
            # lexical error
            raise ParseError(
                nonterminal="Lexer",
                token=Token("BAD", s, t.start, t.end, logical_index),
                expected_kinds=['identifier, number, keyword "while", or a valid punctuation/operator'],
            )

        tokens.append(Token(kind, s, t.start, t.end, logical_index))
        logical_index += 1
        i += 1

    # Add EOF marker.
    if tokens:
        eof_pos = tokens[-1].end
    else:
        eof_pos = (0, 0)
    tokens.append(Token("EOF", "", eof_pos, eof_pos, logical_index))

    return tokens


def current_token():
    """Returns current token."""
    return tokens[pos]


def consume(expected_kind, nonterm_name):
    """
    Consumes one token of the given kind.
    If it doesn't match, raises ParseError mentioning the non-terminal,
    the position in token stream, the source file location, and expected vs found.
    """
    global pos
    tok = current_token()
    if tok.kind != expected_kind:
        raise ParseError(
            nonterminal=nonterm_name,
            token=tok,
            expected_kinds=[expected_kind],
        )
    pos += 1
    return tok


def consume_placeholder(expected_kind, nonterm_name):
    """
    If the current token is the placeholder for this non-terminal,
    consume it and mark that a placeholder was seen.
    Returns True if a placeholder was consumed, False otherwise.
    """
    global pos, saw_placeholder
    tok = current_token()
    if tok.kind == expected_kind:
        saw_placeholder = True
        pos += 1
        return True
    return False


def parse_StmtList():
    # Placeholder: <StmtList>
    if consume_placeholder("NONTERM_STMTLIST", "StmtList"):
        return

    tok = current_token()

    # <StmtList> ::= <Stmt> <StmtList>
    if tok.kind in (
        "ID",                 
        "WHILE",              
        "NONTERM_STMT",       
        "NONTERM_ASSIGNMENT",
        "NONTERM_WHILELOOP",
        "NONTERM_IDENTIFIER",
    ):
        parse_Stmt()
        parse_StmtList()
        return

    # null-production if next is in FOLLOW(StmtList): '}', EOF
    if tok.kind in ("RBRACE", "EOF"):
        return

    expected = [
        "ID", "WHILE", "NONTERM_STMT",
        "NONTERM_ASSIGNMENT", "NONTERM_WHILELOOP", "NONTERM_IDENTIFIER",
        "RBRACE", "EOF",
    ]
    raise ParseError("StmtList", tok, expected_kinds=expected)



def parse_Stmt():
    # Placeholder: <Stmt>
    if consume_placeholder("NONTERM_STMT", "Stmt"):
        return

    tok = current_token()

    # <Stmt> ::= <Assignment>
    if tok.kind in ("ID", "NONTERM_ASSIGNMENT", "NONTERM_IDENTIFIER"):
        parse_Assignment()
        return

    # <Stmt> ::= <WhileLoop>
    if tok.kind in ("WHILE", "NONTERM_WHILELOOP"):
        parse_WhileLoop()
        return

    expected = [
        "ID", "WHILE",
        "NONTERM_ASSIGNMENT", "NONTERM_IDENTIFIER",
        "NONTERM_WHILELOOP",
    ]
    raise ParseError("Stmt", tok, expected_kinds=expected)



def parse_Assignment():
    # Placeholder: <Assignment>
    if consume_placeholder("NONTERM_ASSIGNMENT", "Assignment"):
        return

    # <Assignment> ::= <Identifier> "=" <Expr> ";"
    parse_Identifier()
    consume("ASSIGN", "Assignment")
    parse_Expr()
    consume("SEMI", "Assignment")


def parse_WhileLoop():
    # Placeholder: <WhileLoop>
    if consume_placeholder("NONTERM_WHILELOOP", "WhileLoop"):
        return

    # <WhileLoop> ::= "while" "(" <Condition> ")" "{" <StmtList> "}"
    consume("WHILE", "WhileLoop")
    consume("LPAREN", "WhileLoop")
    parse_Condition()
    consume("RPAREN", "WhileLoop")
    consume("LBRACE", "WhileLoop")
    parse_StmtList()
    consume("RBRACE", "WhileLoop")


def parse_Condition():
    # Placeholder: <Condition>
    if consume_placeholder("NONTERM_CONDITION", "Condition"):
        return

    # <Condition> ::= <Expr> <RelOp> <Expr>
    parse_Expr()
    parse_RelOp()
    parse_Expr()


def parse_RelOp():
    # Placeholder: <RelOp>
    if consume_placeholder("NONTERM_RELOP", "RelOp"):
        return

    tok = current_token()

    # <RelOp> ::= "==" | "!=" | "<" | "<="
    if tok.kind in ("EQEQ", "NEQ", "LT", "LE"):
        consume(tok.kind, "RelOp")
        return

    expected = ["EQEQ", "NEQ", "LT", "LE"]
    raise ParseError("RelOp", tok, expected_kinds=expected)


def parse_Expr():
    # Placeholder: <Expr>
    if consume_placeholder("NONTERM_EXPR", "Expr"):
        return

    # <Expr> ::= <Term> <ExprTail>
    parse_Term()
    parse_ExprTail()


def parse_ExprTail():
    # Placeholder: <ExprTail>
    if consume_placeholder("NONTERM_EXPRTAIL", "ExprTail"):
        return

    tok = current_token()

    # <ExprTail> ::= "+" <Term> <ExprTail>
    if tok.kind == "PLUS":
        consume("PLUS", "ExprTail")
        parse_Term()
        parse_ExprTail()
        return

    # <ExprTail> ::= "-" <Term> <ExprTail>
    if tok.kind == "MINUS":
        consume("MINUS", "ExprTail")
        parse_Term()
        parse_ExprTail()
        return

    # null-production when we next is in FOLLOW(ExprTail)
    if tok.kind in ("SEMI", "RPAREN", "RBRACE", "EQEQ", "NEQ", "LT", "LE", "EOF"):
        return

    expected = [
    "PLUS", "MINUS",
    "SEMI", "RPAREN", "RBRACE",
    "EQEQ", "NEQ", "LT", "LE", "EOF",
    ]
    raise ParseError("ExprTail", tok, expected_kinds=expected)


def parse_Term():
    # Placeholder: <Term>
    if consume_placeholder("NONTERM_TERM", "Term"):
        return

    # <Term> ::= <Factor> <TermTail>
    parse_Factor()
    parse_TermTail()


def parse_TermTail():
    # Placeholder: <TermTail>
    if consume_placeholder("NONTERM_TERMTAIL", "TermTail"):
        return

    tok = current_token()

    # <TermTail> ::= "*" <Factor> <TermTail>
    if tok.kind == "STAR":
        consume("STAR", "TermTail")
        parse_Factor()
        parse_TermTail()
        return

    # <TermTail> ::= "/" <Factor> <TermTail>
    if tok.kind == "SLASH":
        consume("SLASH", "TermTail")
        parse_Factor()
        parse_TermTail()
        return

    # null-production when next is in FOLLOW(TermTail)
    if tok.kind in (
        "PLUS", "MINUS", "SEMI",
        "RPAREN", "RBRACE",
        "EQEQ", "NEQ", "LT", "LE",
        "EOF",
    ):
        return

    expected = [
        "STAR", "SLASH",
        "PLUS", "MINUS", "SEMI",
        "RPAREN", "RBRACE",
        "EQEQ", "NEQ", "LT", "LE",
        "EOF",
    ]
    raise ParseError("TermTail", tok, expected_kinds=expected)


def parse_Factor():
    # Placeholder: <Factor>
    if consume_placeholder("NONTERM_FACTOR", "Factor"):
        return

    tok = current_token()

    # <Factor> ::= <Identifier>
    if tok.kind in ("ID", "NONTERM_IDENTIFIER"):
        parse_Identifier()
        return

    # <Factor> ::= <Number> 
    if tok.kind in ("NUM", "PLUS", "MINUS", "NONTERM_NUMBER", "NONTERM_SIGN"):
        parse_Number()
        return

    # <Factor> ::= "(" <Expr> ")"
    if tok.kind == "LPAREN":
        consume("LPAREN", "Factor")
        parse_Expr()
        consume("RPAREN", "Factor")
        return

    expected = [
    "ID", "NUM", "LPAREN",
    "PLUS", "MINUS",
    "NONTERM_IDENTIFIER", "NONTERM_NUMBER", "NONTERM_SIGN",
    ]
    raise ParseError("Factor", tok, expected_kinds=expected)


def parse_Identifier():
    # Placeholder: <Identifier>
    if consume_placeholder("NONTERM_IDENTIFIER", "Identifier"):
        return

    # <Identifier> ::= "_" <AlphaNum>
    consume("ID", "Identifier")


def parse_Sign():
    # Placeholder: <Sign>
    if consume_placeholder("NONTERM_SIGN", "Sign"):
        return

    tok = current_token()

    # <Sign> ::= "+" | "-"
    if tok.kind in ("PLUS", "MINUS"):
        consume(tok.kind, "Sign")
        return

    expected = ["PLUS", "MINUS"]
    raise ParseError("Sign", tok, expected_kinds=expected)


def parse_Number():
    # Placeholder: <Number>
    if consume_placeholder("NONTERM_NUMBER", "Number"):
        return
    
    tok = current_token()

    # <Number> ::= <Sign> <Digits> | <Digits>
    if tok.kind in ("PLUS", "MINUS", "NONTERM_SIGN"):
        parse_Sign()
        consume("NUM", "Number")
    else:
        consume("NUM", "Number")


def main():
    global tokens, pos, saw_placeholder

    srcFile = sys.argv[1]
    with tokenize._builtin_open(srcFile, 'rb') as f:
        tokList = list(tokenize.tokenize(f.readline))

    try:
        # 1) Lexing
        tokens = build_tokens(tokList)

        # 2) Initialise parser state
        pos = 0                  # Index in tokens list.
        saw_placeholder = False  # Is there a non-terminal placeholder in the sentential form?

        # 3) Parse starting from <StmtList>
        parse_StmtList()
        consume("EOF", "StmtList")

        # 4) Distinguish sentence vs sentential form
        if saw_placeholder:
            print("OK")
        else:
            print("ok")

    except ParseError as e:
        print(e)


if __name__ == "__main__":
    main()