// Query SMART health on Macs exposing an internal NVMe drive as disk0.
#include <stdio.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/storage/nvme/NVMeSMARTLibExternal.h>

int main(void) {
    io_service_t dev = IOServiceGetMatchingService(kIOMainPortDefault,
        IOBSDNameMatching(kIOMainPortDefault, 0, "disk0"));
    while (dev) {
        IOCFPlugInInterface **plugin = NULL;
        SInt32 score;
        if (!IOCreatePlugInInterfaceForService(dev, kIONVMeSMARTUserClientTypeID,
                kIOCFPlugInInterfaceID, &plugin, &score) && plugin) {
            IONVMeSMARTInterface **nvme = NULL;
            if (!(*plugin)->QueryInterface(plugin, CFUUIDGetUUIDBytes(kIONVMeSMARTInterfaceID),
                    (LPVOID *)&nvme) && nvme) {
                NVMeSMARTData data = {0};
                if (!(*nvme)->SMARTReadData(nvme, &data)) {
                    printf("disk0 | Written %.2f TB | Estimated endurance used %u%% | "
                           "Critical warning 0x%x | Media errors %llu\n",
                           data.DATA_UNITS_WRITTEN[0] * 512000.0 / 1e12,
                           data.PERCENTAGE_USED, data.CRITICAL_WARNING, data.MEDIA_ERRORS[0]);
                    return 0;
                }
            }
        }
        io_service_t parent;
        if (IORegistryEntryGetParentEntry(dev, kIOServicePlane, &parent)) break;
        IOObjectRelease(dev);
        dev = parent;
    }
    fprintf(stderr, "SMART data unavailable for disk0. Try diskutil info disk0.\n");
    return 1;
}
