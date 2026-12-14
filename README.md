# down-VRchat

GitHub Actions から VRChat の公開ワールド情報を取得し、結果を GitHub Release に ZIP として保存するツールです。

## 取得対象

- `config/worlds.txt` に指定したワールドの公開メタデータ（ワールド名、作者、説明、ID、公開されているAPI情報など）
- 公開サムネイル（APIレスポンスに画像URLが含まれる場合）
- `config/authorized_worlds.txt` に明示的に登録した、所有または作者から取得許可を得ているワールドのUnity package（APIがダウンロードURLを返す場合のみ）

**重要:** 公開ワールドであることは、Unityアセットの複製・再配布許可を意味しません。他人のワールドは、作者から明示的な許可を得ている場合に限り、許可リストへ追加してください。このツールはアクセス制御の回避、保護コンテンツの復号、非公開データの取得を行いません。APIがパッケージURLを返さない場合、Unity packageは取得できません。

## 設定

1. `config/worlds.txt` に取得したいワールドIDを1行ずつ記載します。
2. Unity packageの取得許可があるワールドだけを `config/authorized_worlds.txt` に記載します。
3. GitHubリポジトリの **Actions** タブを開きます。
4. **Download VRChat worlds** を選び、**Run workflow** を実行します。
5. 完了後、Actions実行結果または Releases からZIPとSHA-256チェックサムを取得します。

ワールドIDの形式は `wrld_...` です。両方の設定ファイルはコメント行（`#`）に対応しています。

## GitHub Actions

ワークフローは手動実行専用です。GitHub Release作成のため、ワークフローに `contents: write` 権限を付与しています。追加のVRChat認証情報やGitHub PATは必要ありません。GitHub標準の `GITHUB_TOKEN` を使用します。

`include_authorized_assets` を無効にすると、許可リストに登録されていてもUnity packageはダウンロードしません。

## 出力

```
output/
  summary.json
  wrld_.../
    world.json
    thumbnail
    packages/
      android-<version>.unitypackage
      standalonewindows-<version>.unitypackage
```

APIが返すフィールドやパッケージURLはワールド・プラットフォームによって異なります。取得できたファイルのみRelease ZIPに含まれます。

## 注意事項

- VRChat APIの利用規約・レート制限に従ってください。
- 取得したコンテンツの利用・保管・配布について、作者の許可とVRChatの規約を確認してください。
- GitHub Releasesは公開リポジトリでは第三者も閲覧できます。許可のないアセットや個人情報をアップロードしないでください。

## VRCW構造解析

1. **Actions** タブで **Analyze VRCW release asset** を選びます。
2. **Run workflow** を押します。
3. Release tag は `kaguya`、Asset name は `VRChat_2dfd7562_PC_v8.vrcw` のまま実行します。
4. 実行ログの Summary、または Actions の Artifacts から `vrcw-analysis-kaguya` を取得します。

解析レポートにはファイルのSHA-256、Unityバージョン、内部ファイル数、Unityオブジェクトの型別件数、テクスチャ／スプライトの寸法を記録します。解析対象のモデル・画像・音声・スクリプト等の実データは抽出・保存しません。レポートArtifactの保存期間は14日です。
