// 뚝딱 웹(whip-up)의 유형 카탈로그에서 지금 만들 수 있는 변형문제 유형을 뽑아 JSON 으로 찍는다 → backend/app/tukddak_catalog.json
// __WHIPUP_REPO__ 는 뚝딱 저장소의 위치로 바꿔서 쓴다. tests/test_tukddak_contract.py 가 이 파일로 카탈로그를 다시 뽑아 견준다.
// 손으로 다시 만들 때(뚝딱 저장소에는 아무것도 쓰지 않는다):
//   sed "s#__WHIPUP_REPO__#$WHIPUP_REPO#g" scripts/tukddak/export_catalog.ts > /tmp/entry.ts
//   (cd $WHIPUP_REPO && node_modules/.bin/esbuild /tmp/entry.ts --bundle --format=esm --platform=node --outfile=/tmp/entry.mjs) && node /tmp/entry.mjs > app/tukddak_catalog.json
import { VARIANT_CATALOG, VARIANT_TAXONOMY_VERSION, OPENENDED_TAXONOMY_VERSION, isSubtypeReady, variantTypeLabel, variantAddressForTypeId } from '__WHIPUP_REPO__/src/utils/variantCatalog';
import { isFixedChoiceType } from '__WHIPUP_REPO__/src/utils/difficultyApplicability';
const types: unknown[] = [];
for (const c of VARIANT_CATALOG) for (const s of c.subtypes) {
  if (!isSubtypeReady(s)) continue;
  for (const id of s.typeIds) {
    const a = variantAddressForTypeId(id)!;
    types.push({ type_id: id, l1: a.l1, l2: a.l2, ...(a.axes ? { axes: a.axes } : {}), label: variantTypeLabel(id) ?? c.displayName, category: c.displayName, format: c.format, fixed_choice: isFixedChoiceType(id), stem: s.stem });
  }
}
console.log(JSON.stringify({ taxonomy: VARIANT_TAXONOMY_VERSION, open_ended_taxonomy: OPENENDED_TAXONOMY_VERSION, types }, null, 1));
