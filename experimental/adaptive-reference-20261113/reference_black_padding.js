async function toggleReferenceBlackPadding() {
  const reference = state.reference;
  if (!reference || state.uploading || state.analyzing) return;

  const generation = state.generation;
  let changedGeneration = null;
  ++state.uploading;
  setButtons();
  status('正在检查参考图边框…', 'busy');
  try {
    const result = await api('/api/reference-black-padding', {reference_id: reference.id});
    if (generation !== state.generation) return;
    if (result.media.id === reference.id) {
      status('未找到符合条件的对称纯黑上下边。');
      return;
    }
    const message = result.rows_per_edge
      ? '已去掉参考图的纯黑上下边，正在更新调色。'
      : '已恢复完整参考图，正在更新调色。';
    invalidate(message, true);
    changedGeneration = state.generation;
    showMedia('reference', result.media);
    await showFrame('reference');
  } catch (error) {
    if (generation === state.generation || changedGeneration === state.generation) status(error.message, 'error');
  } finally {
    --state.uploading;
    setButtons();
    if (changedGeneration === state.generation && state.uploading === 0) await analyze(true);
    else autoAnalyze();
  }
}

$('reference-black-padding').addEventListener('click', toggleReferenceBlackPadding);
