export function useExtracted() {
    return (idOrObj: any) => {
        if (typeof idOrObj === 'string') return idOrObj;
        return idOrObj?.message || idOrObj?.id || "";
    };
}
