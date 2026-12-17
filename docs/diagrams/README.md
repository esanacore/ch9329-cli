# Diagrams

`overview.svg` is made from `overview.mmd`. After editing the `.mmd` file, run this from
the repository root, on any platform with Node.js:

```bash
npx @mermaid-js/mermaid-cli -i docs/diagrams/overview.mmd -o docs/diagrams/overview.svg -b white -c docs/diagrams/mermaid-config.json
```
