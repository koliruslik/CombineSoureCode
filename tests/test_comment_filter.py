"""Regression checks for literal preservation and export-only filtering."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from comment_filter import strip_comments


class CommentFilterTests(unittest.TestCase):
    def test_csharp_comments_and_token_boundaries(self):
        source = '/// docs\nclass/**/Example { // note\n/* block\ncomment */int x;\n}\n'
        self.assertEqual(strip_comments(source, '.cs'), 'class    Example {\n          int x;\n}\n')

    def test_csharp_literal_forms(self):
        literals = [
            r'"https://example.com/*path*/"', r'"escaped \" // text"',
            r'@"a ""quote"" // text"', r"'/'", r"'\''",
            '"""raw // text /* text */"""',
            '$"literal // {Call("https://example.com")} /* text */"',
            '$@"literal "" // {Call(@"/*text*/")}"',
            '@$"literal // {42}"',
            '$$"""raw // {text} {{Call("/*text*/")}}"""',
            '$"{value:http://example}"',
            '$"{(flag ? "//" : "/*")}"',
            '$"{global::System.DateTime.Now:yyyy//MM}"',
        ]
        for literal in literals:
            with self.subTest(literal=literal):
                self.assertEqual(strip_comments(f'var x = {literal}; // remove\n', '.cs'),
                                 f'var x = {literal};\n')

    def test_interpolation_expression_comments(self):
        self.assertEqual(strip_comments('$"{Call(/* remove */ new X { Value = "//" })}"', '.csx'),
                         '$"{Call(             new X { Value = "//" })}"')

    def test_python_literals_docstrings_and_comments(self):
        source = '# comment\n"""Doc # stays"""\nurl = "https://x/#tag" # note\n'
        self.assertEqual(strip_comments(source, '.py'),
                         '"""Doc # stays"""\nurl = "https://x/#tag"\n')

    def test_crlf_and_unsupported_extensions(self):
        self.assertEqual(strip_comments('// doc\r\nint x; // note\r\n', '.cs'), 'int x;\r\n')
        self.assertEqual(strip_comments('a/*x*/b', '.json'), 'a/*x*/b')

    def test_interactive_selection(self):
        launcher = Path(__file__).resolve().parents[1] / 'combine_code.py'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'sample.cs').write_text('// remove\nclass C {}', encoding='utf-8')
            output = root / 'listing.txt'
            for flag, answer, removed in (([], 'y', True), ([], '', False),
                                          (['--keep-comments'], '', False)):
                with self.subTest(flag=flag, answer=answer):
                    result = subprocess.run(
                        [sys.executable, str(launcher), '--ext', '.cs', '--exclude', 'tests',
                         '--no-file-timestamps', '--format', 'plain', '--output', str(output), *flag],
                        input=f'1\n{root}\n\n{answer}\n', capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual('// remove' not in output.read_text(encoding='utf-8'), removed)
                    self.assertEqual('Remove C#' in result.stdout, not flag)

    def test_failed_python_filter_preserves_existing_report(self):
        launcher = Path(__file__).resolve().parents[1] / 'combine_code.py'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'broken.py').write_text('"""unterminated', encoding='utf-8')
            output = root / 'listing.txt'
            output.write_text('previous report', encoding='utf-8')
            result = subprocess.run(
                [sys.executable, str(launcher), '--folders', str(root), '--ext', '.py',
                 '--strip-comments', '--output', str(output)], capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn('Cannot strip Python comments', result.stdout)
            self.assertEqual(output.read_text(encoding='utf-8'), 'previous report')
            self.assertEqual(list(root.glob('*.tmp')), [])

    def test_cli_formats_and_default_preserve_sources(self):
        launcher = Path(__file__).resolve().parents[1] / 'combine_code.py'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'sample.cs'
            original = '/// docs\nclass Example { string Url = "https://x"; } // note\n'
            source.write_text(original, encoding='utf-8')
            for profile in ('report', 'labeled', 'plain'):
                for enabled in (False, True):
                    with self.subTest(profile=profile, enabled=enabled):
                        output = root / 'listing.txt'
                        args = [sys.executable, str(launcher), '--folders', str(root),
                                '--ext', '.cs', '--format', profile, '--output', str(output)]
                        if enabled:
                            args.append('--strip-comments')
                        result = subprocess.run(args, capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        report = output.read_text(encoding='utf-8')
                        self.assertEqual('/// docs' in report, not enabled)
                        self.assertEqual('// note' in report, not enabled)
                        self.assertIn('https://x', report)
                        self.assertEqual(source.read_text(encoding='utf-8'), original)


if __name__ == '__main__':
    unittest.main()
