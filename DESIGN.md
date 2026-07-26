# hayate-sql 設計

## TL;DR

AI時代にはSQLの生成コストが下がる一方、スキーマ不整合・結果型ドリフト・
cardinality違反・遅いクエリの混入が増える。`hayate-sql`はSQLを書かない。
**人間またはAIが書いたDB固有SQLを、検証可能な実行契約へ変える。**

## 1. 決定

1ファイル1 statementのSQLを唯一の真実とする。コメントで宣言するのは以下だけ。

- query名
- application側の引数名とbind順
- `:one` / `:one?` / `:many` / `:exec`
- 返却列名とPython annotation
- deadline

SQL方言、placeholder、index hint、CTE、RETURNING、JSON/FTSなどはDBのものを
そのまま使う。共通ASTへの変換や最低共通分母化は行わない。

## 2. 実行境界

```
native .sql
    │ parse
    ▼
Query(name, SQL, params, columns, cardinality, timeout)
    │ generate
    ▼
typed Python function
    │ run
    ├── SQLiteDatabase  ─ sqlite3
    ├── D1Database      ─ prepare/bind/all|run + Sessions
    └── AsyncpgDatabase ─ fetch|execute + native transaction
```

`BaseDatabase`が共通化するのはbind、timeout、row shape、cardinality、telemetryのみ。
transactionは共通Protocolに入れない。

## 3. 安全性

- 値は常にdriverのparameter bindingへ渡す。値のSQL文字列連結APIを提供しない。
- 引数の欠落と余剰をDBアクセス前に拒否する。
- query結果の列集合が宣言と異なればapplicationへ渡す前に拒否する。
- telemetry eventにはSQL本文と引数値を含めない。
- observer障害はqueryの成功・失敗を変えない。
- PostgreSQL schema checkはtransaction内で行い、成功時も必ずrollbackする。
- SQLite/D1 schema checkはin-memory databaseにだけschemaを適用する。

動的identifier、可変長`IN`、任意ORDER BYは値bindでは解決できない。それらを
便利APIとして追加しない。必要な場合は許可済みidentifierごとに別queryを作るか、
applicationが明示的に安全なSQLを組み立てる。

## 4. 型

初版はrowを`TypedDict`として生成する。実行時には値型ではなく列形状だけを検証する。
SQLiteのINTEGER boolean、PostgreSQLのnumeric、D1のJS境界などを同じruntime typeへ
強制すると、DB固有の事実を隠すからである。

将来decoder需要が実証された場合も、decoderはqueryごとの明示指定とし、ORM modelや
identity mapには発展させない。

## 5. 検証

- SQLite/D1: schemaをin-memory SQLiteへ適用し、全statementを`EXPLAIN`する。
  SELECT系はzero-row subqueryで返却列も照合する。
- PostgreSQL: ephemeral/test databaseへ接続し、schema適用と`prepare`を同一
  transaction内で行う。返却属性を照合した後、transactionをrollbackする。
- 実行時: 全backendでcardinalityとrow shapeを再検証する。
- D1: mockだけで完了とせず、公開wheelと同じartifactをworkerd bundleへ入れ、
  local D1 migrationを適用して4 cardinalityとtelemetry非漏えいを実行検証する。

`EXPLAIN` plan regression budgetは次版候補。まずFolioMCPを含む実利用で、
固定すべきplan指標と誤検知条件を収集する。

FolioMCPでの初回dogfoodでは、生成moduleがpostponed annotationsを強制すると
consumer側の実行規約と衝突し、strict Ruffで`cast`表現も警告されることが分かった。
生成物からfuture importを除き、`cast`の型式を文字列化したうえで、consumer側の
formatterを通した生成物同期checkを標準運用とした。

## 6. migrationの責務境界

FolioMCPでforward-only D1 migrationの実需要が確認できたため、migration履歴を
schema checkの入力として扱う。ただし、本番DBを更新するrunnerは同じ責務に含めない。

| 責務 | hayate-sql core | 将来の別ツール候補 |
|---|---|---|
| numbered SQLの探索・順序検証 | 持つ | 再利用する |
| disposable DBへの全履歴replay | 持つ | 再利用する |
| 最終schemaに対するquery contract検証 | 持つ | 持たない |
| create / status / plan / apply | 持たない | 需要が成立した場合に持つ |
| 適用済みtable・checksum・排他lock | 持たない | DB別に設計する |
| backup・復旧・deployment orchestration | 持たない | platform toolへ委譲する |

別リポジトリ案には、本番書き込みのtrust boundaryと依存をcoreから隔離できる利点がある。
一方、migration replayは既存のSQLite/PostgreSQL schema checkと同じ処理であり、
別packageにすると利用者が同じSQLを二重設定する。そのため**検証はcore、適用は外部**
を現在の境界とする。

D1はWrangler、SQLAlchemy modelを所有するPostgreSQL projectはAlembicを引き続き使う。
複数projectが同じplain SQL apply/status/lockingを必要とした時だけ、`hayate-migrate`
相当の別packageを判断する。down migrationの自動生成、schema diff、本番自動適用は行わない。

PostgreSQLの`CREATE INDEX CONCURRENTLY`などtransaction外でしか動かないDDLは、
現行のrollback-only checkでは扱わない。需要が確認された場合、明示directiveと
完全に破棄可能なdatabaseを使う別検証modeとして設計する。

## 7. 却下した代替案

| 案 | 却下理由 |
|---|---|
| ORM / Repository | SQLとDB固有機能を隠し、今回の目的と逆 |
| query builder | AIが直接SQLを書ける時代には新しい中間言語が負債になる |
| 方言変換 | 最適なSQLと実際のexecution planを損なう |
| 共通transaction API | D1 SessionsとRDB transactionは同じ意味ではない |
| 暗黙retry | writeの重複実行を起こし得る。policyはapplicationの責務 |
| runtime model強制 | driver固有値を不正確に正規化する |

## 8. マイルストーン

| 版 | 内容 |
|---|---|
| v0.1 | contract parser、typed generation、SQLite/D1/asyncpg execution、schema/migration check、実workerd D1 gate |
| v0.2候補 | FolioMCP実利用から抽出したD1 batch、PostgreSQL/D1 plan regression |
| 将来 | plain SQL migration apply/status/lockingの需要が複数projectで確認できた場合のみ別package化 |
