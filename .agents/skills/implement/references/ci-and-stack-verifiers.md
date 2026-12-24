# CI & Stack Verifiers

Loaded in Phase 4 to discover which checks to run.

## 1. Detection Table

Prefer commands defined by the project (package scripts, Makefile, CI) over defaults below.

| Stack | Detect via | Typecheck / build | Lint | Tests |
| :--- | :--- | :--- | :--- | :--- |
| TypeScript / Node | `package.json`, `tsconfig.json` | `npx tsc --noEmit`, `npm run build` | `npm run lint`, `npx eslint .`, `npx biome check .` | `npm test`, `npx vitest run`, `npx jest` |
| Python | `pyproject.toml`, `requirements.txt` | `pyright`, `mypy .` | `ruff check .` | `pytest` |
| Rust | `Cargo.toml` | `cargo check --all-targets` | `cargo clippy` | `cargo test` |
| Go | `go.mod` | `go build ./...` | `go vet ./...` | `go test ./...` |
| .NET | `*.csproj`, `*.sln` | `dotnet build --no-restore` | built-in analyzers | `dotnet test --no-build` |
| Java / Kotlin | `pom.xml`, `build.gradle*` | `./mvnw -q compile`, `./gradlew build -x test` | project linters | `./mvnw test`, `./gradlew test` |
| Flutter / Dart | `pubspec.yaml` | `flutter analyze` | `dart format --output=none --set-exit-if-changed .` | `flutter test` |
| Plain Node scripts | `scripts/verify-*.mjs` | `node --check <file>` | n/a | `node scripts/verify-*.mjs` |

Use the package manager indicated by the lockfile (`pnpm-lock.yaml`, `yarn.lock`, `bun.lockb`, otherwise npm). Do not install dependencies unless the plan requires it.

## 2. Checks Must Not Stage Files

- NEVER run `lint-staged`, `husky` hooks, or `pre-commit run` (they call `git add`).
- Run underlying tools directly (`eslint`, `prettier --check`, `tsc --noEmit`).
- Use check modes only. Avoid `--fix`, `prettier --write`, and `cargo fmt` unless the plan calls for formatting.

## 3. Mirroring GitHub Actions

When `verification.mirror_github_actions_ci` is true and `.github/workflows/*.yml|yaml` exist:

1. Select workflows triggered by `pull_request`, or by `push` to the base branch.
2. Extract each job's `run:` steps and the `working-directory` that applies.
3. Run only safe equivalents: build, typecheck, lint, test, schema or docs verification.
4. Skip steps that:
   - deploy, publish, release, or push (`docker push`, `npm publish`, `gh release`, `aws`, `gcloud`, `kubectl`)
   - need secrets (`${{ secrets.* }}`) or external services unavailable locally
   - mutate git state (`git add`, `git commit`, `git push`, `git tag`)
5. Replace Linux-specific syntax with a PowerShell-safe equivalent on Windows, or report it as an `E#` environment blocker if no equivalent exists.
6. Record each skipped step and the reason in the report.

## 4. Ordering and Reporting

Run layers in order: compiler, linter, tests, CI mirror. Skip duplicates (if the CI step runs the same command as a plan check, run it once). Report each check with the command, its source (manifest, plan, or workflow file), and the result.
