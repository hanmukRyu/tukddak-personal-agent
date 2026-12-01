import { VARIANT_CATALOG, VARIANT_TAXONOMY_VERSION, OPENENDED_TAXONOMY_VERSION, isSubtypeReady, variantTypeLabel, variantAddressForTypeId } from '/Users/hanmook/Project/edu_project/tukttak_figma/src/utils/variantCatalog';
import { isFixedChoiceType } from '/Users/hanmook/Project/edu_project/tukttak_figma/src/utils/difficultyApplicability';
const types: unknown[] = [];
for (const c of VARIANT_CATALOG) for (const s of c.subtypes) {
  if (!isSubtypeReady(s)) continue;
  for (const id of s.typeIds) {
    const a = variantAddressForTypeId(id)!;
    types.push({ type_id: id, l1: a.l1, l2: a.l2, ...(a.axes ? { axes: a.axes } : {}), label: variantTypeLabel(id) ?? c.displayName, category: c.displayName, format: c.format, fixed_choice: isFixedChoiceType(id), stem: s.stem });
  }
}
console.log(JSON.stringify({ taxonomy: VARIANT_TAXONOMY_VERSION, open_ended_taxonomy: OPENENDED_TAXONOMY_VERSION, types }, null, 1));
