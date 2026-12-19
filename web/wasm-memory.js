// 아이폰 브라우저는 4GB 까지 늘릴 수 있는 메모리 예약을 거절한다 ("Out of memory"). 상한을 낮춰 만든다
(() => {
  const Memory = WebAssembly.Memory;
  const phone = /iPhone|iPad|iPod|Android/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  const Capped = function (wanted) {
    const limits = [16384, 8192, 4096].filter(limit => limit >= wanted.initial && limit < wanted.maximum); // 64KB 단위
    if (!wanted.shared || !limits.length) return new Memory(wanted);
    let error;
    for (const maximum of phone ? limits : [wanted.maximum, ...limits]) {
      try { return new Memory({ ...wanted, maximum }); } catch (e) { error = e; }
    }
    throw error;
  };
  Capped.prototype = Memory.prototype;
  WebAssembly.Memory = Capped;
})();
