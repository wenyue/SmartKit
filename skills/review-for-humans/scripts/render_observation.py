"""Format one independently assessed O finding for the body and closing of a review."""

import argparse
import json
import re
import sys


def single_line(value: str) -> str:
    if not value.strip() or len(value.splitlines()) != 1 or value != value.strip():
        raise argparse.ArgumentTypeError("expected one nonempty line without surrounding whitespace")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('id', help='Continuous O identifier, for example O1.')
    parser.add_argument('--label', required=True, type=single_line, help='Localized incidental observation label.')
    parser.add_argument('--issue', required=True, type=single_line, help='Standalone sentence stating the concrete issue.')
    parser.add_argument('--context', required=True, type=single_line, help='Verified context and evidence of independence.')
    parser.add_argument('--verdict', required=True, type=single_line, help='Localized Markdown verdict including the icon and any defect severity.')
    parser.add_argument('--impact', required=True, type=single_line, help='Concrete consequence, benefit or unresolved judgment.')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--remedy', type=single_line, help='What would change and how.')
    action.add_argument('--evidence-request', type=single_line, help='Evidence needed to resolve a material uncertainty.')
    parser.add_argument('--estimate', type=single_line, help='Localized complexity and estimated handwritten non-test lines for a remedy.')
    parser.add_argument('--fullwidth', action='store_true', help='Use fullwidth pipe and colon without spaces, as in Chinese reports.')
    args = parser.parse_args()
    if not re.fullmatch(r'O[1-9][0-9]*', args.id):
        parser.error('expected an O identifier such as O1')
    label = r'\*\*[^*]+\*\*'
    if not re.fullmatch(rf'❌ (?:⚖️|🎨) {label} · \*\*P[0-3]\*\*|🎨 {label}|⚠️ (?:⚖️|🎨) {label}', args.verdict):
        parser.error('use the verdict icon and bold label; defects also require a bold severity from P0 to P3')
    if bool(args.remedy) != bool(args.estimate):
        parser.error('--estimate is required with --remedy and omitted with --evidence-request')

    if args.estimate and not re.fullmatch(r'.+ · .+', args.estimate):
        parser.error('--estimate needs localized complexity and line count separated by " · "')

    pipe, colon = ('｜', '：') if args.fullwidth else (' | ', ': ')
    advice = args.evidence_request or f'{args.estimate}{colon}{args.remedy}'
    body = (f'**{args.id}** · {args.label}{pipe}{args.issue}\n\n'
            f'> {args.context}\n>\n> {args.verdict}{colon}{args.impact}\n>\n> 💡 {advice}')
    # The same assessed issue supplies the standalone closing even for a late follow-up.
    result = {'body': body, 'closing': f'{args.id}{colon}{args.issue}'}
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + '\n').encode('utf-8'))


if __name__ == '__main__':
    main()
