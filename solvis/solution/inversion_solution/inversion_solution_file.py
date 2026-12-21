"""
An InversionSolution archive file helper.

Supports files in OpenSHA InversionSolution archive format.

It provides conversions from the original file formats to pandas dataframe instances
with caching and some error handling.
"""

import io
import json
import logging
import time
import zipfile
from collections import defaultdict
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import geopandas as gpd
import pandas as pd

from solvis.dochelper import inherit_docstrings

if TYPE_CHECKING:
    from pandera.typing import DataFrame

    from ..dataframe_models import FaultSectionSchema, RuptureRateSchema, RuptureSchema

log = logging.getLogger(__name__)

ZIP_METHOD = zipfile.ZIP_STORED

WARNING = """
# Attention

This Inversion Solution archive has been modified
using the Solvis Python library.

Data may have been filtered out of an original
Inversion Solution archive file:
 - 'solution/rates.csv'
 - 'ruptures/properties.csv'
 - 'ruptures/indices.csv'
 - 'ruptures/average_slips.csv'

"""  # warning added to archives that have been modified by Solvis.


def data_to_zip_direct(z, data, name):
    log.debug(f'data_to_zip_direct {name}')
    zinfo = zipfile.ZipInfo(name, time.localtime()[:6])
    zinfo.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(zinfo, data)


def reindex_dataframe(dataframe: pd.DataFrame) -> pd.DataFrame:
    new_df = dataframe.copy().reset_index(drop=True).drop(columns=['Rupture Index'])  # , errors='ignore')
    new_df.index = new_df.index.rename('Rupture Index')
    # print("NEW DF", new_df)
    return new_df


@inherit_docstrings
class InversionSolutionFile:
    """
    Class to handle the OpenSHA modular archive file form.

    Methods:
        to_archive: serialise an instance to a zip archive.
    """

    RATES_PATH = 'solution/rates.csv'
    """description of RATES_PATH
    """
    RUPTS_PATH = 'ruptures/properties.csv'
    INDICES_PATH = 'ruptures/indices.csv'
    AVG_SLIPS_PATH = 'ruptures/average_slips.csv'
    FAULTS_PATH = 'ruptures/fault_sections.geojson'
    METADATA_PATH = 'metadata.json'
    LOGIC_TREE_PATH = 'ruptures/logic_tree_branch.json'
    SECT_SLIP_RATES_PATH = 'ruptures/sect_slip_rates.csv'
    WARNING_PATH = 'WARNING.md'

    DATAFRAMES = [RATES_PATH, RUPTS_PATH, INDICES_PATH, AVG_SLIPS_PATH]

    def __init__(self) -> None:
        """Initializes the InversionSolutionFile object."""
        self._rates: pd.DataFrame | None = None
        self._ruptures: pd.DataFrame | None = None
        self._indices: pd.DataFrame | None = None
        self._section_target_slip_rates: pd.DataFrame | None = None
        self._average_slips: pd.DataFrame | None = None
        self._archive_path: Path | None = None
        self._archive: io.BytesIO | None = None

    def _copy_archive_source(self, source: 'InversionSolutionFile') -> None:
        """Use the same source archive as `source`, so `to_archive` can clone its non-dataframe files.

        Copies the archive path, and gives this file its own buffer over the source's in-memory archive
        (set by `from_archive(BytesIO)`). Sharing one BytesIO would let ZipFiles in different threads
        move each other's read position.

        Args:
            source: the solution file to take the archive from.
        """
        self._archive_path = source._archive_path
        # getvalue() hands BytesIO the same bytes object, so nothing is copied until a buffer is written to.
        self._archive = io.BytesIO(source._archive.getvalue()) if source._archive is not None else None

    def _write_dataframes(self, zip_archive: zipfile.ZipFile, reindex: bool = False):
        """
        Writes the dataframes to a zip archive.

        :param zip_archive: The zip archive to write to.
        :param reindex: Whether or not to reindex the dataframes before writing them.
        """
        rates = reindex_dataframe(self.rupture_rates) if reindex else self.rupture_rates
        rupts = reindex_dataframe(self.ruptures) if reindex else self.ruptures
        indices = reindex_dataframe(self.indices) if reindex else self.indices
        slips = reindex_dataframe(self.average_slips) if reindex else self.average_slips

        data_to_zip_direct(zip_archive, rates.to_csv(index=reindex), self.RATES_PATH)
        data_to_zip_direct(zip_archive, rupts.to_csv(index=reindex), self.RUPTS_PATH)
        data_to_zip_direct(zip_archive, indices.to_csv(index=reindex), self.INDICES_PATH)
        data_to_zip_direct(zip_archive, slips.to_csv(index=reindex), self.AVG_SLIPS_PATH)

    def to_archive(self, archive_path_or_buffer: Path | str | io.BytesIO, base_archive_path=None, compat=False):
        """Write the current solution file to a new zip archive.

        Optionally cloning data from a base archive.

        In non-compatible mode (the default) rupture ids may not be a contiguous, 0-based sequence,
        so the archive will not be suitable for use with opensha. Compatible mode will reindex rupture tables,
        so that the original rutpure ids are lost.

        Args:
            archive_path_or_buffer: path or buffrer to write.
            base_archive_path: path to an InversionSolution archive to clone data from.
            compat: if True reindex the dataframes so that the archive remains compatible with opensha.
        """
        if base_archive_path is None:
            # try to use this archive, rather than a base archive
            zin = self.archive
        else:
            zin = zipfile.ZipFile(base_archive_path, 'r')

        log.debug(f'create zipfile {archive_path_or_buffer} with method {ZIP_METHOD}')
        # build in memory, so afterwards `archive` reads what was written, even if the file is later removed
        out = archive_path_or_buffer if isinstance(archive_path_or_buffer, io.BytesIO) else io.BytesIO()
        zout = zipfile.ZipFile(out, 'w', ZIP_METHOD)

        skip = [*self.DATAFRAMES, self.WARNING_PATH]
        log.debug(f'to_archive: skipping files: {skip}')
        # this copies in memory, skipping the files we write ourselves below
        for item in zin.infolist():
            if item.filename in skip:
                continue
            log.debug(f"writing to zipfile: {item.filename}")
            buffer = zin.read(item.filename)
            zout.writestr(item, buffer)

        if compat:
            self._write_dataframes(zout, reindex=True)
        else:
            self._write_dataframes(zout, reindex=False)

        data_to_zip_direct(zout, WARNING, self.WARNING_PATH)
        zout.close()  # write the central directory; this doesn't close the buffer

        if not isinstance(archive_path_or_buffer, io.BytesIO):
            Path(archive_path_or_buffer).write_bytes(out.getvalue())
            self._archive_path = cast(Path, archive_path_or_buffer)
        self._archive = out

    @property
    def archive_path(self) -> Path | None:
        """
        Get the path to the current archive file.

        Returns:
            The path to the archive file, or None if the archive is in a buffer.
        """
        return self._archive_path

    @property
    def archive(self) -> zipfile.ZipFile:
        """
        Open and cache the zip archive.

        This property opens the zip archive from the specified path or buffer,
        caches it in memory for efficient access, and returns a `zipfile.ZipFile`
        object. If the archive is already cached, it simply returns the cached
        version.

        Returns:
            A `zipfile.ZipFile` object representing the open archive.
        """
        return zipfile.ZipFile(self._archive_buffer())

    def _archive_buffer(self) -> io.BytesIO:
        """Get the in-memory archive, loading it from the archive path on first use.

        Use this rather than reading `_archive` directly: for a solution loaded from a path,
        `_archive` stays `None` until something loads it.

        Returns:
            The archive bytes as a buffer.

        Raises:
            RuntimeError: if there is neither an in-memory archive nor an archive path.
        """
        log.debug(f'archive path: {self._archive_path} archive: {self._archive} ')
        if self._archive is None:
            if self._archive_path is None:  # pragma: no cover  (this should never happen)
                raise RuntimeError("archive_path cannot be None, unless we have an in-memory archive")
            tic = time.perf_counter()
            self._archive = io.BytesIO(open(self._archive_path, 'rb').read())
            toc = time.perf_counter()
            log.debug(f'archive time to open zipfile {self._archive_path} {toc - tic:2.3f} seconds')
        return self._archive

    def _dataframe_from_csv(self, path, dtype=None):
        """
        Load a dataframe from a CSV file in the archive.

        Args:
            path: The path to the CSV file within the archive.
            dtype: A dictionary specifying data types for specific columns (optional).

        Returns:
            The loaded dataframe.
        """
        log.debug(f'_dataframe_from_csv( {path}, {dtype} )')

        tic = time.perf_counter()
        data = self.archive.open(path)
        toc = time.perf_counter()
        log.debug(f'dataframe_from_csv() time to open datafile {path} {toc - tic:2.3f} seconds')
        tic = time.perf_counter()
        df0 = pd.read_csv(data, dtype=dtype)
        toc = time.perf_counter()
        log.debug(f'dataframe_from_csv() time to load dataframe {path} {toc - tic:2.3f} seconds')
        return df0

    @property
    @cache
    def fault_sections(self) -> 'DataFrame[FaultSectionSchema]':
        """
        Get the fault sections with target slip rates.

        Returns:
            A DataFrame containing fault section data with target slip rates.
        """
        tic = time.perf_counter()
        fault_sections = gpd.read_file(self.archive.open(self.FAULTS_PATH))
        fault_sections = fault_sections.join(self.section_target_slip_rates)
        fault_sections.drop(columns=["SlipRate", "SlipRateStdDev", "Section Index"], inplace=True)
        mapper = {
            "Slip Rate (m/yr)": "Target Slip Rate",
            "Slip Rate Standard Deviation (m/yr)": "Target Slip Rate StdDev",
        }
        fault_sections.rename(columns=mapper, inplace=True)
        toc = time.perf_counter()
        log.debug('fault_sections: time to load fault_sections: %2.3f seconds' % (toc - tic))
        return cast('DataFrame[FaultSectionSchema]', fault_sections)

    @property
    @cache
    def logic_tree_branch(self) -> list[Any]:
        """
        Get the logic tree branches from the archive.

        Returns:
            A list of logic tree branch data.
        """
        ltb = json.load(self.archive.open(self.LOGIC_TREE_PATH))
        if isinstance(ltb, list):
            logic_tree_branch = ltb
        elif isinstance(ltb.get('values'), list):
            logic_tree_branch = ltb.get('values')
        else:  # pragma: no cover
            raise ValueError(f"unhandled logic_tree_branch: {ltb}")
        return logic_tree_branch

    @property
    @cache
    def fault_regime(self) -> str:
        """
        Get the fault regime from the logic tree branches.

        Returns:
            The fault regime name as a string `CRUSTAL` or `SUBDUCTION` respectively.
        """

        def get_regime() -> str:
            for obj in self.logic_tree_branch:  # .get('values'):
                val = obj.get('value')
                if val:
                    name = val.get('name')
                    if name == 'Fault Regime':
                        return val.get('enumName')
            raise ValueError(
                f"expected Fault Regime missing in solution logic tree, see {self.LOGIC_TREE_PATH}."
            )  # pragma: no cover

        return get_regime()

    @property
    def rupture_rates(self) -> 'DataFrame[RuptureRateSchema]':
        """
        Get the rupture rates from the archive.

        Returns:
            A DataFrame containing rupture rate data.
        """
        if self._rates is None:
            dtypes: defaultdict = defaultdict(lambda: 'Float32')
            dtypes["Rupture Index"] = 'UInt32'  # pd.UInt32Dtype()
            dtypes["fault_system"] = pd.CategoricalDtype()
            self._rates = self._dataframe_from_csv(self.RATES_PATH, dtypes)
        return cast('DataFrame[RuptureRateSchema]', self._rates)

    @property
    @cache
    def ruptures(self) -> 'DataFrame[RuptureSchema]':
        """
        Get the ruptures from the archive.

        Returns:
            A DataFrame containing rupture data.
        """
        if self._ruptures is None:
            dtypes: defaultdict = defaultdict(lambda: 'Float32')
            dtypes["Rupture Index"] = 'UInt32'
            self._ruptures = self._dataframe_from_csv(self.RUPTS_PATH, dtypes)
        return cast('DataFrame[RuptureSchema]', self._ruptures)

    @property
    @cache
    def indices(self) -> gpd.GeoDataFrame:
        """
        Get the rupture indices from the archive.

        Returns:
            A GeoDataFrame containing rupture index data.
        """
        if self._indices is None:
            dtypes: defaultdict = defaultdict(lambda: 'Int32')
            self._indices = self._dataframe_from_csv(self.INDICES_PATH, dtypes)
        return self._indices

    @property
    @cache
    def average_slips(self) -> gpd.GeoDataFrame:
        """
        Get the average slips from the archive.

        Returns:
            A GeoDataFrame containing average slip data.
        """
        # dtypes: defaultdict = defaultdict(np.float64)
        if self._average_slips is None:
            dtypes = {}
            dtypes["Rupture Index"] = 'UInt32'
            self._average_slips = self._dataframe_from_csv(self.AVG_SLIPS_PATH, dtypes)
        return self._average_slips

    @property
    def section_target_slip_rates(self) -> gpd.GeoDataFrame:
        """
        Get the section target slip rates from the archive.

        Returns:
            A GeoDataFrame containing section target slip rate data.
        """
        # dtypes: defaultdict = defaultdict(np.float32)
        if self._section_target_slip_rates is None:
            dtypes = {}
            dtypes["Section Index"] = 'UInt32'
            self._section_target_slip_rates = self._dataframe_from_csv(self.SECT_SLIP_RATES_PATH, dtypes)
        return self._section_target_slip_rates

    def set_props(
        self,
        rates: pd.DataFrame,
        ruptures: pd.DataFrame,
        indices: pd.DataFrame,
        fault_sections: pd.DataFrame,
        average_slips: pd.DataFrame,
    ):
        """
        Set the properties for this object.

        Args:
            rates: A DataFrame containing rupture rate data.
            ruptures: A DataFrame containing rupture data.
            indices: A DataFrame containing rupture index data.
            fault_sections: A DataFrame containing fault section data with target slip rates.
            average_slips: A GeoDataFrame containing average slip data.
        """
        self._rates = rates
        self._ruptures = ruptures
        self._fault_sections = fault_sections
        self._indices = indices
        self._average_slips = average_slips
